# 14. Docker và CI/CD

> **Kiến thức triển khai.** Đầu ra: agent service chạy giống nhau trên mọi máy bằng một lệnh, mỗi pull request được kiểm tra tự động, và mỗi lần phát hành đều quay lại được.

## 14.1 Docker: mô hình tư duy

Container là **process bình thường của Linux** được cô lập bằng *namespaces* (nhìn thấy gì) và giới hạn bằng *cgroups* (dùng bao nhiêu). Nó dùng chung kernel với máy chủ, nên nhẹ hơn máy ảo nhưng cô lập yếu hơn.

| Khái niệm | Ý nghĩa |
|---|---|
| Image | Gói chỉ đọc gồm nhiều **layer**: file hệ thống, thư viện, code |
| Container | Một lần chạy của image, thêm một lớp ghi tạm. Xóa container là mất lớp này |
| Volume | Dữ liệu tồn tại độc lập với container |
| Registry | Nơi lưu image: Docker Hub, GHCR |
| Tag | Nhãn **thay đổi được**, ví dụ `python:3.13-slim` |
| Digest | `sha256:...`, định danh **bất biến** của nội dung |

**Layer cache:** mỗi lệnh `COPY`, `RUN` tạo một layer. Khi một layer đổi, mọi layer *sau nó* phải build lại. Vì vậy đặt thứ ít đổi (dependency) trước, thứ hay đổi (source) sau.

## 14.2 Dockerfile cho service Python

```dockerfile title="Dockerfile"
# syntax=docker/dockerfile:1
FROM ghcr.io/astral-sh/uv:0.14.0 AS uv

FROM python:3.13-slim AS build
COPY --from=uv /uv /bin/uv
WORKDIR /app
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project
COPY app ./app

FROM python:3.13-slim
RUN useradd --no-create-home --uid 10001 app
WORKDIR /app
COPY --from=build /app /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s CMD \
  ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/healthz', timeout=2)"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "20"]
```

Vì sao viết như vậy:

- **Multi-stage:** image cuối không có `uv` hay công cụ build, nên nhỏ hơn và ít bề mặt tấn công hơn.
- **Lockfile + `--locked`:** build hỏng nếu `uv.lock` lệch, thay vì âm thầm cài phiên bản khác.
- **Copy lockfile trước source:** sửa code không phải cài lại dependency.
- **Non-root:** process bị chiếm thì hậu quả nhỏ hơn. Code thuộc root nên user `app` không sửa được.
- **`CMD` dạng mảng (exec form):** `uvicorn` là PID 1 và nhận được `SIGTERM`. Dạng chuỗi chạy qua `sh`, tín hiệu dễ bị nuốt và container bị kill sau thời gian chờ.
- **`0.0.0.0`:** bind `127.0.0.1` thì bên ngoài container không gọi vào được.
- **`EXPOSE` chỉ là ghi chú**, không mở cổng.

`.dockerignore` giúp build nhanh và không lọt secret vào image:

```text title=".dockerignore"
.git
.venv
.env*
__pycache__
tests
```

> **Secret:** không truyền qua `ARG` hay `ENV` lúc build, vì ai có image cũng đọc được. Cần secret lúc build thì dùng `RUN --mount=type=secret`. Secret lúc chạy đi qua biến môi trường hoặc file do nền tảng gắn vào.

### Health check

| | Hỏi gì | Khi lỗi |
|---|---|---|
| Liveness `/healthz` | Process còn sống không? | Restart |
| Readiness `/readyz` | Nhận request được chưa? (DB, migration) | Ngừng gửi traffic |

Đừng để liveness phụ thuộc DB: DB chậm sẽ khiến mọi container bị restart, làm sự cố nặng thêm.

```python title="app/main.py"
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import asyncpg
from fastapi import FastAPI, Response


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.db = await asyncpg.create_pool(os.environ["DATABASE_URL"], min_size=1, max_size=5)
    yield
    await app.state.db.close()          # chạy khi nhận SIGTERM


app = FastAPI(lifespan=lifespan)


@app.get("/healthz")
async def healthz() -> dict:
    return {"status": "ok", "version": os.getenv("APP_VERSION", "dev")}


@app.get("/readyz")
async def readyz(response: Response) -> dict:
    try:
        await app.state.db.fetchval("SELECT 1", timeout=2)
    except (OSError, TimeoutError, asyncpg.PostgresError):
        response.status_code = 503
        return {"status": "db_unavailable"}
    return {"status": "ready"}
```

## 14.3 Docker Compose

```yaml title="compose.yaml"
services:
  db:
    image: pgvector/pgvector:pg17
    environment:
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?chưa đặt POSTGRES_PASSWORD}
    volumes:
      - db-data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -h 127.0.0.1 -U postgres"]
      interval: 3s
      retries: 20

  api:
    build: .
    environment:
      DATABASE_URL: postgresql://postgres:${POSTGRES_PASSWORD}@db:5432/postgres
    ports:
      - "127.0.0.1:8000:8000"
    depends_on:
      db:
        condition: service_healthy
    restart: unless-stopped
    read_only: true
    tmpfs: [/tmp]
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
    mem_limit: 512m
    stop_grace_period: 30s

volumes:
  db-data:
```

- Các service gọi nhau bằng **tên service** (`db`), không phải `localhost`. Bên trong container, `localhost` là chính nó.
- `depends_on` không có điều kiện chỉ chờ container *khởi động*, chưa chắc DB đã sẵn sàng. Cần `service_healthy`.
- DB không khai báo `ports` nên chỉ truy cập được trong mạng nội bộ.
- Docker publish cổng có thể **vượt qua luật của `ufw`**. Ghi rõ `127.0.0.1:` và để reverse proxy đứng trước.
- `docker compose down` giữ volume; `down -v` **xóa dữ liệu**.
- `stop_grace_period` phải dài hơn thời gian graceful shutdown của ứng dụng.

### Lệnh cần thuộc

```bash
docker compose up -d --build --wait     # build, chạy, chờ healthy
docker compose logs -f api              # xem log
docker compose exec db psql -U postgres # vào trong container
docker compose ps                       # trạng thái, health
docker stats                            # CPU, RAM
docker history <image>                  # layer nào nặng
docker system df                        # Docker chiếm bao nhiêu đĩa
```

### Gỡ lỗi nhanh

| Triệu chứng | Nguyên nhân hay gặp |
|---|---|
| Container thoát ngay | Đọc `docker logs`; thiếu biến môi trường, sai đường dẫn |
| Exit code 137 | Bị kill: hết RAM (OOM) hoặc quá thời gian chờ khi stop |
| `Connection refused` tới DB | Dùng `localhost` thay tên service, hoặc DB chưa sẵn sàng |
| Chạy ở máy, hỏng ở server | Khác kiến trúc: máy ARM, server x86. Build bằng `--platform` |
| Build luôn cài lại dependency | `COPY . .` đặt trước bước cài |
| Permission denied ở volume | UID trong container khác chủ thư mục |

### Lưu ý riêng cho ứng dụng AI

- Model tự host: đặt weights ở volume hoặc object storage, không nhét vào image.
- GPU cần NVIDIA Container Toolkit, và image phải khớp phiên bản driver.
- Tool chạy code do model sinh ra phải ở container **riêng**, không mạng, giới hạn tài nguyên. **Không bao giờ** mount `/var/run/docker.sock` vào container của agent: đó là quyền root trên máy chủ.

## 14.4 CI/CD là gì

- **Continuous Integration:** mỗi thay đổi được tự động build và test. Mục đích là phát hiện lỗi trong vài phút.
- **Continuous Delivery:** nhánh chính luôn ở trạng thái phát hành được; bấm nút là deploy.
- **Continuous Deployment:** qua hết kiểm tra thì tự lên production.

```mermaid
flowchart LR
    A["Pull request"] --> B["Lint, type check"]
    B --> C["Unit và integration test"]
    C --> D["Eval nhỏ"]
    D --> E["Merge vào main"]
    E --> F["Build image, đẩy registry"]
    F --> G["Deploy staging"]
    G --> H["Smoke test, eval đầy đủ"]
    H --> I["Người duyệt"]
    I --> J["Deploy production, CÙNG image"]
    J -->|"lỗi"| K["Rollback về image trước"]
```

**Build một lần, deploy nhiều nơi.** Staging và production dùng đúng một image, chỉ khác cấu hình. Build lại cho production nghĩa là chạy thứ chưa từng được test.

## 14.5 GitHub Actions

| Khái niệm | Ý nghĩa |
|---|---|
| Workflow | File YAML trong `.github/workflows/` |
| Event | Kích hoạt: `push`, `pull_request`, `schedule`, `workflow_dispatch` |
| Job | Chạy trên một máy mới; các job chạy **song song** trừ khi có `needs` |
| Step | Chạy tuần tự, chung filesystem trong job |
| Service | Container phụ, ví dụ PostgreSQL cho test |
| Artifact / cache | Truyền file giữa các job / tăng tốc lần sau |
| Environment | `staging`, `production`: secret riêng, luật phê duyệt |

```yaml title=".github/workflows/ci.yml"
name: ci
on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read

concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: ${{ github.event_name == 'pull_request' }}

jobs:
  test:
    runs-on: ubuntu-latest
    timeout-minutes: 15
    services:
      db:
        image: pgvector/pgvector:pg17
        env:
          POSTGRES_PASSWORD: test
        ports: ["5432:5432"]
        options: >-
          --health-cmd "pg_isready -U postgres"
          --health-interval 5s
          --health-retries 10
    env:
      DATABASE_URL: postgresql://postgres:test@localhost:5432/postgres
    steps:
      - uses: actions/checkout@v7
      - uses: astral-sh/setup-uv@v10.4.2
        with:
          enable-cache: true
      - run: uv sync --locked
      - run: uv run ruff check .
      - run: uv run ruff format --check .
      - run: uv run mypy app
      - run: uv run pytest

  image:
    if: github.event_name == 'push'
    needs: test
    runs-on: ubuntu-latest
    permissions:
      contents: read
      packages: write
    outputs:
      digest: ${{ steps.build.outputs.digest }}
    steps:
      - uses: actions/checkout@v7
      - uses: docker/setup-buildx-action@v4
      - uses: docker/login-action@v4
        with:
          registry: ghcr.io
          username: ${{ github.actor }}
          password: ${{ secrets.GITHUB_TOKEN }}
      - id: build
        uses: docker/build-push-action@v7
        with:
          push: true
          tags: ghcr.io/my-org/agent-api:${{ github.sha }}
          cache-from: type=gha
          cache-to: type=gha,mode=max
```

Đọc hiểu file này:

- Job `image` chỉ chạy khi push lên `main` **và** test đã đạt.
- Tag bằng commit SHA nên truy ngược được image về đúng dòng code. Đừng deploy tag `latest`.
- `concurrency` hủy lần chạy cũ khi bạn push tiếp vào cùng pull request.
- Trong service container của GitHub Actions, job chạy thẳng trên máy ảo thì gọi DB qua `localhost`.

### Bảo mật pipeline

CI có quyền push image và deploy, nên là mục tiêu tấn công giá trị.

- `permissions` tối thiểu, chỉ mở thêm ở job cần.
- Action bên thứ ba nên **pin bằng commit SHA đầy đủ**: tag có thể bị trỏ sang mã độc. Dùng Dependabot hoặc Renovate để cập nhật.
- **OIDC** thay cho khóa cloud dài hạn: GitHub cấp token ngắn hạn, cloud kiểm tra đúng repo và nhánh.
- Cẩn thận với `pull_request_target`: nó có secret. Không checkout và chạy code của fork trong đó.
- Không nội suy `${{ github.event.pull_request.title }}` vào `run:`, vì đó là script injection. Truyền qua `env`.
- Bật secret scanning; quét lỗ hổng image và dependency.

### Test trong pipeline AI

| Loại | Khi nào | Model |
|---|---|---|
| Unit, policy, state machine | Mỗi PR | Giả lập |
| Integration: DB, checkpoint, tenant | Mỗi PR | Giả lập |
| Eval nhỏ (20-30 ca) | PR đổi prompt, tool, model | Thật, có budget |
| Eval đầy đủ, tấn công | Hằng đêm, trước phát hành | Thật |

Không để test phụ thuộc mạng chặn mọi PR: provider chập chờn sẽ khiến mọi người quen bỏ qua CI đỏ. PR từ fork mặc định không nhận secret, nên eval với model thật phải do người có quyền kích hoạt. Prompt là code: đổi prompt cũng phải qua PR và eval. Cách đặt ngưỡng xem [chương 12](12-evaluation.md).

## 14.6 Chiến lược deploy

| Cách | Hoạt động | Đánh đổi |
|---|---|---|
| Recreate | Tắt cũ, bật mới | Đơn giản, có downtime |
| Rolling | Thay dần từng instance | Hai phiên bản chạy cùng lúc |
| Blue-green | Dựng bản mới song song, chuyển traffic | Rollback nhanh, tốn gấp đôi tài nguyên |
| Canary | Cho 5% traffic trước, theo dõi, rồi tăng | An toàn nhất, cần metric tốt |

Canary đặc biệt hợp với thay đổi prompt và model, vì eval offline không bắt được hết.

**Deploy khác release:** đưa code lên nhưng ẩn sau *feature flag*, bật dần cho từng tenant.

### Migration không downtime

Rolling deploy khiến code cũ và mới cùng dùng một DB. Đổi schema theo **expand → migrate → contract**:

1. **Expand:** thêm cột mới, cho phép NULL. Code cũ vẫn chạy.
2. **Migrate:** code mới ghi cả hai cột, chép dữ liệu cũ theo lô.
3. **Contract:** khi không còn code nào dùng cột cũ mới xóa, ở lần phát hành sau.

Migration chạy thành **một bước riêng** trước khi deploy, không chạy trong lúc mỗi instance khởi động. Trên PostgreSQL, tạo index bảng lớn bằng `CREATE INDEX CONCURRENTLY` để không khóa ghi, và đặt `lock_timeout`.

### Rollback

Rollback code là chạy lại image trước đó. DB thường **không** rollback được an toàn, đó là lý do cần expand/contract. Với hệ AI, phải quay lại được cả prompt, model ID, cấu hình tool và index. Run đang chờ phê duyệt cần tương thích với cả hai phiên bản, xem [LangGraph](07-langgraph.md).

## 14.7 Reverse proxy, TLS và SSE

```nginx
location /api/ {
    proxy_pass http://127.0.0.1:8000/;
    proxy_http_version 1.1;
    proxy_set_header Connection "";
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_buffering off;       # không có dòng này, token dồn lại rồi hiện một lần
    proxy_read_timeout 1h;     # kèm heartbeat ": ping" mỗi 15-30 giây
}
```

TLS kết thúc ở proxy. Caddy tự xin và gia hạn chứng chỉ, cấu hình ngắn hơn. Firewall chỉ mở 80, 443 và SSH bằng key.

## 14.8 Backup và cấu hình

- **Backup chưa từng restore thì chưa phải backup.** Diễn tập định kỳ và đo thời gian.
- **RPO:** chấp nhận mất bao nhiêu dữ liệu. **RTO:** bao lâu phải chạy lại.
- Backup cả object storage và khóa mã hóa, không chỉ DB. Lưu một bản ở nơi khác.
- **Cấu hình theo môi trường** nằm ngoài image. Thiếu biến bắt buộc thì ứng dụng phải hỏng ngay lúc khởi động.
- **Xoay secret:** thêm khóa mới, chuyển sang dùng, xác nhận, rồi thu hồi khóa cũ.

**Khi nào cần Kubernetes?** Khi có nhiều service, nhiều máy, cần tự mở rộng và có người vận hành. Một máy chủ với Compose, hoặc nền tảng container được quản lý sẵn, đủ cho phần lớn sản phẩm giai đoạn đầu.

## Thực hành

1. Dựng ba file ở trên, chạy `docker compose up -d --build --wait`, gọi `/readyz`. Dừng `db` và xem `/readyz` trả 503 trong khi `/healthz` vẫn 200.
2. Sửa một dòng code rồi build lại; xác nhận bước `uv sync` hiện `CACHED`. Chuyển `COPY app` lên trước `uv sync` và so sánh.
3. Đổi `CMD` sang dạng chuỗi, đo thời gian `docker compose stop api` trước và sau.
4. Tạo PR làm hỏng một test; bật branch protection để không merge được.
5. Deploy một phiên bản lỗi lên staging rồi rollback. Ghi lại mất bao lâu.

## Tự kiểm tra

<details markdown>
<summary>Vì sao không nên deploy bằng tag <code>latest</code>?</summary>

Tag thay đổi được: không biết đang chạy code nào, hai máy có thể chạy hai bản khác nhau, và rollback không có chỗ để quay về. Dùng tag theo commit SHA, hoặc chắc chắn nhất là digest.

</details>

<details markdown>
<summary>Container khác máy ảo ở điểm nào quan trọng cho bảo mật?</summary>

Container dùng chung kernel, nên lỗ hổng kernel có thể cho phép thoát ra máy chủ. Máy ảo có kernel riêng. Vì vậy khi chạy code không tin cậy do agent sinh ra, nên cân nhắc gVisor hoặc microVM thay vì container thường.

</details>

<details markdown>
<summary>Vì sao rolling deploy cùng lúc với đổi tên cột sẽ gây lỗi?</summary>

Trong lúc chuyển, instance cũ vẫn truy vấn tên cột cũ, còn instance mới dùng tên mới. Đổi tên trực tiếp chắc chắn làm hỏng một bên. Cần expand → migrate → contract qua nhiều lần phát hành.

</details>

<details markdown>
<summary>CI cho agent khác CI thông thường ở đâu?</summary>

Phần tất định (policy, state, idempotency) test như bình thường với model giả lập. Phần không tất định dùng eval có ngưỡng theo tỷ lệ, có budget, và chỉ chạy khi thay đổi có liên quan.

</details>

**Tài liệu:** [Docker](https://docs.docker.com/) · [Dockerfile best practices](https://docs.docker.com/build/building/best-practices/) · [uv trong Docker](https://docs.astral.sh/uv/guides/integration/docker/) · [GitHub Actions](https://docs.github.com/actions) · [Bảo mật Actions](https://docs.github.com/actions/reference/security/secure-use)
