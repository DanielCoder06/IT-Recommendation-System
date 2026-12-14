# RSIT - IT Recommendation System

Hệ thống gợi ý việc làm IT dựa trên phân tích ngữ nghĩa (**Semantic Similarity**). RSIT cho phép người dùng tải CV định dạng PDF, trích xuất nội dung và so khớp với các tin tuyển dụng IT trong PostgreSQL để đề xuất Top-K công việc phù hợp nhất.

## 🚀 Công nghệ sử dụng

- **Backend:** Python, FastAPI, Uvicorn.
- **Frontend:** HTML, CSS, Vanilla JavaScript.
- **Database:** PostgreSQL, `pgvector` (`vector(384)`).
- **AI/ML:** Sentence Transformers (`all-MiniLM-L6-v2`, 384 dimensions), NumPy.
- **PDF Processing:** PyMuPDF (`pymupdf`).
- **Deployment:** Docker, Docker Compose.

## 📁 Cấu trúc dự án

| Thành phần | Vai trò |
|---|---|
| `server.py`, `src/app.py` | Điểm khởi chạy FastAPI, cấu hình CORS, static files (`/static`) |
| `src/config/` | Quản lý cấu hình bằng Pydantic Settings (`settings`) |
| `src/controllers/` | API endpoints (`/health`, `/api/jobs`, `/api/jobs/update`, `/api/recommend-cv`) |
| `src/models/` | Entity (`raw_job.py`), DDL schema (`schema.py`) và PostgreSQL repositories |
| `src/services/sources/` | Thu thập job từ Arbeitnow và Jobicy |
| `src/services/processing/` | Lọc IT jobs, quản lý vòng đời job, trích xuất & chunking CV/JD |
| `src/services/embeddings/` | Load `all-MiniLM-L6-v2` và encode vector L2-normalized |
| `src/services/matching/` | Index JD chunks (`chunk_indexer.py`), tính điểm (`chunk_job_scorer.py`), đề xuất (`matching_service.py`) |
| `public/` | Giao diện web (`index.html`, `main.js`, `style.css`) |
| `scripts/` | Script bảo trì & kiểm tra (`backfill_job_chunks.py`, `inspect_*`, `compare_cv_jd_chunks.py`) |
| `tests/` | Bộ Unit Tests và Integration Tests (`unittest`) |

## 🔄 Luồng hoạt động

1. **Thu thập & Index JD:** Lấy dữ liệu từ Arbeitnow/Jobicy → lọc IT jobs (`filter_it_jobs`) → lưu `jobs` → tách và phân loại JD (`REQUIREMENT`, `RESPONSIBILITY`, `GENERAL`, `BENEFIT`, ...) → encode các chunk cốt lõi (`REQUIREMENT`, `RESPONSIBILITY`) lưu vào `job_chunks` và RAM cache.
2. **Xử lý CV & Matching:** Người dùng upload CV PDF (`POST /api/recommend-cv`) → trích xuất dòng/section (`MATCHING_SECTIONS`) → chia nhỏ bằng `SemanticChunker` → encode vector → so khớp với các job `active` trong cửa sổ `MATCH_RECENCY_DAYS` (mặc định loại `senior`).
3. **Hiển thị Frontend:** Trả về Top-K công việc kèm `Overall Matching Score`, cảnh báo `LOW EVIDENCE` (nếu JD chỉ có 1 CORE chunk) và bảng chi tiết các cặp JD–CV sắp xếp theo độ tương đồng giảm dần.

## 🎯 Cơ chế Matching & Ranking hiện tại

- **Bi-Encoder:** `all-MiniLM-L6-v2` (384 chiều, chuẩn hóa L2).
- **Independent Best-Match:** Mỗi JD CORE chunk (`REQUIREMENT` hoặc `RESPONSIBILITY`) độc lập chọn CV chunk có Cosine Similarity cao nhất (`np.argmax` theo hàng). Một CV chunk được phép ghép với nhiều JD chunks; không áp dụng ngưỡng cắt similarity.
- **Tính điểm & Xếp hạng:** `Job Score = mean(best_similarities)` trên toàn bộ JD CORE chunks (không dùng Top-K, không trọng số giữa hai category). Danh sách kết quả được sắp xếp giảm dần theo `job_score` và lấy Top-K (`TOP_K = 10`).

## 🗄️ Database

- **`jobs`:** Lưu thông tin tin tuyển dụng (`id`, `source`, `external_id`, `title`, `company`, `location`, `description`, `job_url`, `posted_date`, `experience`, `status`, ...).
- **`job_chunks`:** Lưu từng chunk JD và embedding (`job_id`, `chunk_index`, `category`, `text`, `embedding vector(384)`, `model_name`, `description_hash`).

## ⚙️ Cài đặt & Chạy dự án

**1. Clone dự án & tạo file môi trường**

```powershell
git clone <repository-url>
cd IT-Recommendation-System
cp .env.example .env
```

**2. Khởi động Database**

```powershell
docker compose up -d postgres
```

**3. Tạo môi trường Python & cài dependencies**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**4. Khởi chạy hệ thống**

```powershell
python server.py
```

Truy cập: `http://localhost:8000`

## 🧪 Kiểm thử

Chạy toàn bộ Unit Tests & Integration Tests (không phụ thuộc PostgreSQL hay Internet):

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## 🐳 Docker Commands

```bash
docker compose start postgres     # Khởi động Database
docker compose stop postgres      # Dừng Database
docker compose ps                 # Xem trạng thái
docker compose logs -f postgres   # Xem log
docker compose down -v            # Xóa Database và dữ liệu (cẩn thận)
```

## ⚠️ Hạn chế hiện tại

- Một số JD trong dữ liệu thực tế không có hoặc có rất ít CORE chunks (`REQUIREMENT`/`RESPONSIBILITY`) do quy tắc nhận diện heading của `jd_classifier` và `jd_parser`.
- Một số JD chunks sinh ra có độ dài ngắn hoặc chỉ là tiêu đề phụ.
- Chưa có kiểm thử UI tự động trên trình duyệt (mới kiểm thử qua `unittest` và FastAPI `TestClient`).

---

**Developed by:** [Nguyễn Minh Khôi]

**_Đồ án Niên Luận Cơ Sở Ngành_**
