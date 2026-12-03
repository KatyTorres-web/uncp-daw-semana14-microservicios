# Florería: Ecosistema de Microservicios (Auth + Catálogo)

Práctica Grupal Semana 14 · Desarrollo de Aplicaciones Web (IS093A) · UNCP

| Integrante | Rama | Responsabilidad | Roles técnicos |
|---|---|---|---|
| Ramos Tacza, Camilda | `dev/camilda-auth` | `auth-service/`, `k8s/auth/` | Arquitecta de Microservicios & DB · Especialista en Comunicación & Seguridad (JWT) |
| Torres Ambrosio, Katherine Medally | `dev/katherine-catalog` | `catalog-service/`, `k8s/catalog/`, `cliente/` | Ingeniera de Contenedores & K8s · QA de Observabilidad & Escalado |

Dos servicios Django **independientes**, cada uno con **su propia base de datos PostgreSQL**, contenedorizados (multi-stage, non-root) y desplegados en **Minikube**:

- **auth-service**: registra usuarios y **emite JWT** (SimpleJWT, HS256, con `iss`, `aud`, `username` y `rol`).
- **catalog-service**: catálogo de la florería; **valida el JWT** en un middleware propio y **llama a auth-service** con un cliente HTTP con *retries*, *timeout* y `X-Request-ID`.

## Estructura

```
.
├── auth-service/            Servicio de autenticación (Django + DRF + SimpleJWT)
│   ├── auth_service/        settings (BD auth_db, JWT, logs JSON), urls
│   ├── accounts/            models (Perfil/rol), views (JWT, me, health, metrics), middleware (X-Request-ID)
│   ├── Dockerfile           multi-stage, usuario 10001 (non-root), HEALTHCHECK
│   └── requirements.txt
├── catalog-service/         Servicio de catálogo (Django + DRF)
│   ├── catalog_service/     settings (BD catalog_db, JWT, AUTH_SERVICE_URL)
│   ├── catalog/
│   │   ├── middleware.py    JWTValidationMiddleware + X-Request-ID + métricas
│   │   ├── utils/client.py  cliente inter-servicio (retries + backoff + timeout)
│   │   └── views.py         productos, health (BD + auth), metrics
│   ├── Dockerfile
│   └── requirements.txt
├── k8s/
│   ├── namespace.yaml  secrets.example.yaml  ingress.yaml  networkpolicy.yaml
│   ├── auth/           configmap · postgres (PVC+Deployment+Service) · deployment · service
│   └── catalog/        configmap · postgres (PVC+Deployment+Service) · deployment · service
├── cliente/cliente.py       Script que autentica, consulta y maneja 401 / 429 / 503
├── docker-compose.yml       Entorno de desarrollo (4 contenedores)
├── .env.example             Variables de ejemplo (el .env real no se sube)
└── docs/capturas/           Evidencias
```

## Arquitectura

```mermaid
flowchart LR
    CLI[Cliente externo<br/>cliente.py / Postman] -->|http://floreria.local| ING[Ingress NGINX]
    subgraph K8S[Minikube - namespace floreria]
        ING -->|/api/auth| SA[Service auth-service]
        ING -->|/api/catalog| SC[Service catalog-service]
        SA --> PA[Pods auth-service x N]
        SC --> PC[Pods catalog-service x N]
        PC -->|GET /api/auth/me/<br/>Bearer + X-Request-ID<br/>timeout 2s/3s, 3 retries| SA
        PA --> DBA[(auth-db<br/>PostgreSQL 15)]
        PC --> DBC[(catalog-db<br/>PostgreSQL 15)]
        CMA[ConfigMap + Secret auth] -.-> PA
        CMC[ConfigMap + Secret catalog] -.-> PC
    end
```

```
Cliente externo ──► Ingress (floreria.local)
                     ├─ /api/auth     ─► auth-service (Deployment, N pods) ─► auth-db    (PVC)
                     └─ /api/catalog  ─► catalog-service (N pods) ────────► catalog-db (PVC)
                                              │
                                              └─ HTTP interno: http://auth-service:8000/api/auth/me/
```

**Bounded contexts:** *Identidad* (usuarios, roles, credenciales) vive solo en `auth_db`; *Catálogo* (categorías, productos) vive solo en `catalog_db`. No hay joins ni código compartido: el catálogo guarda el `username` que llega en el JWT (`creado_por`), no una FK a usuarios. Cada servicio tiene **sus propias migraciones** (`accounts/migrations`, `catalog/migrations`) que se ejecutan en su `initContainer`.

## Matriz de comunicación

| Origen | Destino | Método y endpoint | Headers | Timeout | Retry policy | Respuestas |
|---|---|---|---|---|---|---|
| Cliente | auth-service | `POST /api/auth/token/` | `Content-Type`, `X-Request-ID` | 5 s (cliente) | Sin retry (no idempotente) · limitado a 10/min | 200 JWT · 401 · 429 |
| Cliente | auth-service | `POST /api/auth/token/refresh/` | `Content-Type` | 5 s | Sin retry | 200 · 401 |
| Cliente | auth-service | `POST /api/auth/register/` | `Content-Type` | 5 s | Sin retry | 201 · 400 |
| Cliente | catalog-service | `GET /api/catalog/productos/` | `X-Request-ID`, `Authorization` (opcional) | 5 s | El cliente reintenta tras `Retry-After` | 200 · 401 (token inválido) · 429 |
| Cliente | catalog-service | `POST/PUT/PATCH/DELETE /api/catalog/productos/` | `Authorization: Bearer`, `X-Request-ID` | 15 s | Sin retry (no idempotente) | 201/200/204 · 401 · 403 · 503 |
| catalog-service | auth-service | `GET /api/auth/me/` | `Authorization: Bearer` (propagado), `X-Request-ID` (propagado) | conexión 2 s · lectura 3 s | 3 reintentos, backoff exponencial 0.5 s → 1 s → 2 s, solo ante error de conexión o 502/503/504 | 200 · 401 · **503 al cliente si se agotan los reintentos** |
| catalog-service | auth-service | `GET /health/live/` | `X-Request-ID` | 2 s / 3 s | Igual que arriba | Estado de la dependencia en `/health/` |
| kubelet | ambos | `GET /health/ready/` · `GET /health/live/` | `Host: localhost` | 3 s | `failureThreshold: 3` | 200 · 503 |
| Prometheus (opcional) | ambos | `GET /metrics/` | - | - | - | texto Prometheus |

## Seguridad

- **JWT HS256** firmado por auth-service; catalog-service valida firma, `exp`, `iss=auth-service` y `aud=floreria` **sin consultar la BD de auth** (stateless). Token inválido o vencido: 401.
- **Roles en el token** (`admin`, `vendedor`, `cliente`): solo admin o vendedor modifican el catálogo (403 para cliente).
- **Secrets** de K8s por servicio (`auth-secrets`, `catalog-secrets`); `secrets.yaml` y `.env` están en `.gitignore`.
- **Contenedores:** multi-stage, `USER 10001`, `runAsNonRoot`, `allowPrivilegeEscalation: false`, `capabilities: drop ALL`.
- **Redes:** en Compose, cada BD está en una red `internal` solo con su servicio; en K8s, las BD son ClusterIP y hay `NetworkPolicy` (cada BD solo acepta a su servicio).
- **Throttling:** login 10/min (fuerza bruta), catálogo anónimo 30/min y autenticado 120/min (429).

## Observabilidad y escalado

| Endpoint | Uso | Responde |
|---|---|---|
| `/health/live/` | livenessProbe | 200 si el proceso responde (no toca la BD) |
| `/health/ready/` | readinessProbe | 200 si su BD responde; 503 si no |
| `/health/` | diagnóstico | Detalle de la BD y, en catálogo, de auth-service (`ok` / `degraded` / `error`) |
| `/metrics/` | métricas | `http_requests_total` por método y estado, `service_uptime_seconds`, latencia promedio, `catalog_productos_total` |

- Logs en JSON con `request_id`: el mismo `X-Request-ID` aparece en los logs de catalog-service y de auth-service.
- `RollingUpdate` con `maxSurge: 1` y `maxUnavailable: 0`, `terminationGracePeriodSeconds: 30` y `gunicorn --graceful-timeout 20`.

## Ejecución

### A) Docker Compose (desarrollo)

```powershell
copy .env.example .env          # y cambiar los valores
docker compose up --build -d
docker compose ps
python cliente/cliente.py       # (pip install requests)
```

- auth-service: http://127.0.0.1:8001/health/
- catalog-service: http://127.0.0.1:8002/api/catalog/productos/

### B) Kubernetes (Minikube)

```powershell
minikube start --driver=docker --cpus=2 --memory=4096
minikube addons enable ingress
minikube addons enable metrics-server

docker compose build                       # crea auth-service:1.0 y catalog-service:1.0
minikube image load auth-service:1.0
minikube image load catalog-service:1.0

kubectl apply -f k8s/namespace.yaml
copy k8s\secrets.example.yaml k8s\secrets.yaml   # cambiar valores
kubectl apply -f k8s/secrets.yaml
kubectl apply -f k8s/auth/ -f k8s/catalog/
kubectl apply -f k8s/ingress.yaml -f k8s/networkpolicy.yaml

kubectl get pods,svc,ingress -n floreria
kubectl rollout status deployment/auth-service -n floreria
```

Acceso por Ingress: en una terminal **de administrador** ejecute `minikube tunnel` y agregue `127.0.0.1 floreria.local` en `C:\Windows\System32\drivers\etc\hosts`. Luego:

```powershell
python cliente/cliente.py --auth http://floreria.local --catalog http://floreria.local
```

Escalado: `kubectl scale deployment/catalog-service --replicas=3 -n floreria`

Usuarios de prueba: `admin`, `vendedor1`, `cliente1` (contraseña: `DEMO_PASSWORD`).

## Capturas

### auth-service (Camilda)

| | |
|---|---|
| Emisión del JWT (`TokenConRolSerializer` + `SIMPLE_JWT`) | ![](docs/capturas/camilda/01-jwt-codigo.png) |
| Dockerfile multi-stage y non-root | ![](docs/capturas/camilda/02-dockerfile.png) |
| `docker compose ps` (4 servicios) | ![](docs/capturas/camilda/03-compose-ps.png) |
| Respuesta JWT válida | ![](docs/capturas/camilda/04-jwt-respuesta.png) |
| `kubectl get pods,svc,ingress -n floreria` | ![](docs/capturas/camilda/05-kubectl-get.png) |
| Logs con `X-Request-ID` | ![](docs/capturas/camilda/06-logs.png) |

### catalog-service (Katherine)

| | |
|---|---|
| Middleware JWT y cliente con retries | ![](docs/capturas/katherine/01-middleware-client.png) |
| Deployment con readiness y liveness | ![](docs/capturas/katherine/02-probes.png) |
| `cliente.py`: 201, 401 y 429 | ![](docs/capturas/katherine/03-cliente.png) |
| 503 con auth-service caído | ![](docs/capturas/katherine/04-503.png) |
| Escalado a 3 réplicas | ![](docs/capturas/katherine/05-escalado.png) |
| `/health/`, `/metrics/` y `kubectl top pods` | ![](docs/capturas/katherine/06-health-metrics.png) |

## Decisiones técnicas

1. **HS256 con clave compartida solo entre los dos servicios:** simple para el laboratorio. En producción se usaría RS256 (auth firma con clave privada; catalog valida con la pública).
2. **Validación local del JWT + llamada a `/me/` solo al escribir:** las lecturas no dependen de auth-service (si cae, el catálogo sigue respondiendo); las escrituras confirman el usuario en línea.
3. **Readiness depende solo de la BD propia:** si cae auth-service, los pods de catálogo no salen del balanceo; `/health/` lo informa como `degraded` y las escrituras responden 503.
4. **Retries solo en GET** (idempotentes) y ante errores transitorios: evita duplicar operaciones.
5. **Migraciones en `initContainer`:** cada servicio migra su propia BD antes de arrancar; el seed es idempotente para que escalar no duplique datos.
6. **`replicas: 1` inicial** y escalado con `kubectl scale`: evita que varios `initContainer` migren a la vez en el primer despliegue.

## Reflexión técnica

**¿Cuándo justifica un monolito vs microservicios?** Un monolito es mejor cuando el equipo es pequeño, el dominio aún cambia y no hay necesidades de escalado distintas por módulo: un solo despliegue, transacciones ACID y depuración simple. Los microservicios se justifican cuando existen *bounded contexts* claros (aquí, identidad y catálogo), equipos que despliegan por separado, partes con cargas muy distintas (el catálogo recibe muchas más lecturas que el login) o requisitos de aislamiento de fallos. El costo es real: red, consistencia eventual, observabilidad distribuida y CI/CD por servicio. Para una florería pequeña, un monolito modular sería suficiente; los microservicios se justifican si crece a marketplace o app móvil con mucho tráfico.

**¿Qué falla primero si se omite la readinessProbe?** El Service empieza a enviar tráfico al pod apenas el contenedor arranca, aunque gunicorn aún no escuche o la BD no esté lista. Los primeros clientes reciben errores de conexión o 500 durante cada despliegue, escalado o reinicio. En un rolling update, K8s también daría por "listo" un pod defectuoso y retiraría los pods sanos, con lo que el error llega a todos los usuarios.

**¿Cómo escala K8s sin downtime?** El Deployment crea pods nuevos y el Service solo los agrega cuando pasan la readinessProbe. En un rollout, `maxSurge: 1` y `maxUnavailable: 0` crean primero el pod nuevo y retiran uno viejo solo cuando el nuevo está listo. Al eliminar un pod, K8s lo saca del Service, envía SIGTERM y gunicorn termina las peticiones en curso (`graceful-timeout`) dentro de `terminationGracePeriodSeconds`. Con `kubectl scale --replicas=3` (o un HPA por CPU) solo se suman réplicas, que reciben tráfico al estar listas.
