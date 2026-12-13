document.addEventListener("DOMContentLoaded", () => {
  // ==================== CÁC HÀM DÙNG CHUNG ====================

  const isValidHttpUrl = (str) => {
    if (!str) return false;

    try {
      return ["http:", "https:"].includes(new URL(str).protocol);
    } catch {
      return false;
    }
  };

  // Escape dữ liệu trước khi đưa vào innerHTML
  const escapeHtml = (value) => {
    return String(value ?? "").replace(/[&<>"']/g, (char) => {
      const entities = {
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;",
      };

      return entities[char];
    });
  };

  // Chuyển trạng thái job thành nhãn hiển thị
  const getStatusLabel = (status) => {
    const labels = {
      active: "Đang tuyển",
      closed: "Đã đóng",
      expired: "Hết hạn",
    };

    return labels[String(status || "").toLowerCase()] || "Không xác định";
  };

  // Hiển thị trạng thái loading, empty hoặc error
  const showPlaceholder = (container, msg, type = "state-loading") => {
    const element = document.createElement("div");

    const allowedTypes = ["state-loading", "state-empty", "state-error"];

    element.className = `state-placeholder ${
      allowedTypes.includes(type) ? type : "state-loading"
    }`;

    element.textContent = msg;
    container.replaceChildren(element);
  };

  // ==================== MỞ/ĐÓNG CHI TIẾT MATCHING ====================

  window.toggleMatchDetails = (index) => {
    const wrapper = document.getElementById(`details-wrapper-${index}`);

    const btn = document.getElementById(`btn-details-${index}`);

    if (wrapper && btn) {
      wrapper.classList.toggle("open");

      if (wrapper.classList.contains("open")) {
        btn.textContent = "🔍 Ẩn chi tiết";
      } else {
        btn.textContent = "🔍 Xem chi tiết kết quả";
      }
    }
  };

  // ==================== 1. LOGIC UPLOAD CV ====================

  const cvForm = document.getElementById("cvForm");
  const cvFileInput = document.getElementById("cvFile");
  const dropZone = document.getElementById("dropZone");
  const dropPrompt = document.getElementById("dropPrompt");
  const fileNameDisplay = document.getElementById("fileNameDisplay");

  const jobsDisplaySection = document.getElementById("jobsDisplaySection");

  const jobsRecommendGrid = document.getElementById("jobsRecommendGrid");

  const recommendCountText = document.getElementById("recommendCountText");

  if (dropZone && cvFileInput) {
    ["dragenter", "dragover", "dragleave", "drop"].forEach((eventName) => {
      document.body.addEventListener(
        eventName,
        (e) => e.preventDefault(),
        false,
      );
    });

    dropZone.addEventListener("dragover", (e) => {
      e.preventDefault();
      dropZone.classList.add("dragover");
    });

    dropZone.addEventListener("dragleave", (e) => {
      e.preventDefault();
      dropZone.classList.remove("dragover");
    });

    dropZone.addEventListener("drop", (e) => {
      e.preventDefault();
      dropZone.classList.remove("dragover");

      const files = e.dataTransfer.files;

      if (files && files.length > 0) {
        const dataTransfer = new DataTransfer();

        dataTransfer.items.add(files[0]);
        cvFileInput.files = dataTransfer.files;

        handleFileSelection(files[0]);
      }
    });
  }

  cvFileInput.addEventListener("change", (e) => {
    if (e.target.files.length > 0) {
      handleFileSelection(e.target.files[0]);
    }
  });

  function handleFileSelection(file) {
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      alert("Vui lòng chọn file .pdf");

      cvFileInput.value = "";
      fileNameDisplay.style.display = "none";
      dropPrompt.style.display = "block";

      return;
    }

    dropPrompt.style.display = "none";
    fileNameDisplay.textContent = file.name;
    fileNameDisplay.style.display = "inline-block";
  }

  cvForm.addEventListener("submit", async (e) => {
    e.preventDefault();

    if (!cvFileInput.files.length) {
      return alert("Vui lòng chọn file CV!");
    }

    const file = cvFileInput.files[0];
    const submitBtn = document.getElementById("btnSubmitCV");

    submitBtn.disabled = true;
    submitBtn.textContent = "Đang tìm kiếm...";

    jobsDisplaySection.style.display = "block";

    recommendCountText.textContent = `(Đang phân tích CV: ${file.name}...)`;

    showPlaceholder(
      jobsRecommendGrid,
      "Đang phân tích cấu trúc, kỹ năng CV...",
    );

    const formData = new FormData();

    formData.append("file", file);
    formData.append("exclude_senior", "true");

    try {
      const res = await fetch("/api/recommend-cv", {
        method: "POST",
        body: formData,
      });

      const resData = await res.json();

      if (!res.ok) {
        throw new Error(resData.detail || "Lỗi phân tích CV");
      }

      const jobs = resData.data || [];

      recommendCountText.textContent = `(Tìm thấy ${jobs.length} công việc phù hợp)`;

      if (jobs.length === 0) {
        return showPlaceholder(
          jobsRecommendGrid,
          "Không tìm thấy công việc phù hợp.",
          "state-empty",
        );
      }

      // Render kết quả Matching
      jobsRecommendGrid.innerHTML = jobs
        .map((job, index) => {
          const link = isValidHttpUrl(job.url)
            ? `
              <a
                href="${escapeHtml(job.url)}"
                target="_blank"
                rel="noopener noreferrer"
              >
                🔗 Ứng tuyển
              </a>
            `
            : "";

          let detailsHtml = "";
          let buttonHtml = "";

          if (job._details && job._details.length > 0) {
            const ev = job._evidence || null;
            const overallScorePct = ev
              ? (Number(ev.overall_score || 0) * 100).toFixed(2)
              : (
                  (job._details.reduce((acc, m) => acc + Number(m.similarity || 0), 0) /
                    job._details.length) *
                  100
                ).toFixed(2);

            const lowEvidenceHtml =
              ev && ev.evidence_status === "SINGLE_CHUNK_LOW_EVIDENCE"
                ? `<div class="evidence-warning"><strong>LOW EVIDENCE:</strong> JD chỉ có một chunk hợp lệ. Điểm Matching hiện tại chỉ phản ánh nội dung này, chưa đủ bằng chứng để đánh giá toàn bộ yêu cầu tuyển dụng.</div>`
                : "";

            const sortedDetails = [...job._details].sort(
              (a, b) => Number(b.similarity || 0) - Number(a.similarity || 0),
            );

            const matchesRows = sortedDetails
              .map((match, pairIndex) => {
                const similarity = Number(match.similarity || 0);
                const category = String(match.category || "").toUpperCase();
                const categoryClass =
                  category === "REQUIREMENT"
                    ? "category-requirement"
                    : category === "RESPONSIBILITY"
                      ? "category-responsibility"
                      : "category-default";
                const jdIdx = match.jd_index !== undefined ? match.jd_index : pairIndex;
                const cvIdx = match.cv_index !== undefined ? match.cv_index : "-";

                return `<tr><td class="col-stt">#${escapeHtml(jdIdx)}</td><td class="col-category"><span class="category-badge ${categoryClass}">${escapeHtml(category || "N/A")}</span></td><td class="col-similarity"><span class="match-score">${(similarity * 100).toFixed(2)}%</span></td><td class="chunk-cell">${escapeHtml(match.jd_text)}</td><td class="chunk-cell">${escapeHtml(match.cv_text)}</td><td class="col-stt">#${escapeHtml(cvIdx)}</td></tr>`;
              })
              .join("");

            detailsHtml = `
              <div
                class="details-wrapper"
                id="details-wrapper-${index}"
              >
                <div class="matching-details">
                  <div class="overall-score-header">
                    <span>Overall Matching Score:</span>
                    <strong class="overall-score-value">${overallScorePct}%</strong>
                  </div>
                  ${lowEvidenceHtml}
                  <h4>Matching Details (${job._details.length} cặp):</h4>
                  <div class="matching-table-container">
                    <table class="matching-table">
                      <thead>
                        <tr>
                          <th>JD</th>
                          <th>Category</th>
                          <th>Similarity</th>
                          <th>JD Chunk</th>
                          <th>Best Matched CV Chunk</th>
                          <th>CV</th>
                        </tr>
                      </thead>
                      <tbody>
                        ${matchesRows}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            `;

            buttonHtml = `
              <button
                class="btn-toggle-details"
                id="btn-details-${index}"
                onclick="toggleMatchDetails(${index})"
              >
                🔍 Xem chi tiết
              </button>
            `;
          }

          return `
            <div
              class="job-card-item"
              style="animation-delay: ${index * 0.08}s"
            >
              <div>
                <div
                  style="
                    display: flex;
                    justify-content: space-between;
                    align-items: flex-start;
                    margin-bottom: 8px;
                  "
                >
                  <div
                    class="job-item-title"
                    style="margin-bottom: 0;"
                  >
                    💼 ${escapeHtml(job.title)}
                  </div>

                  <span class="rank-badge">
                    #${escapeHtml(job.rank)}
                  </span>
                </div>

                <div class="job-item-meta">
                  <strong>🏢 Công ty:</strong>
                  ${escapeHtml(job.company)}
                </div>

                <div class="job-item-meta">
                  <strong>📍 Địa điểm:</strong>
                  ${escapeHtml(job.location)}
                </div>
              </div>

              ${detailsHtml}

              <div class="job-item-footer">
                <div>
                  <span class="status-badge">
                    ${escapeHtml(getStatusLabel(job.status || "active"))}
                  </span>

                  ${buttonHtml}
                </div>

                ${link}
              </div>
            </div>
          `;
        })
        .join("");
    } catch (err) {
      showPlaceholder(
        jobsRecommendGrid,
        err.message || "Lỗi phân tích CV.",
        "state-error",
      );
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "Tìm kiếm";
    }
  });

  // ==================== 2. CHUYỂN TAB & PHÂN TRANG ====================

  const tabRecommend = document.getElementById("tabRecommend");
  const tabAllJobs = document.getElementById("tabAllJobs");

  const pageRecommend = document.getElementById("pageRecommend");
  const pageAllJobs = document.getElementById("pageAllJobs");

  const jobsGrid = document.getElementById("jobsGrid");

  let currentPage = 1;
  let totalPages = 1;

  tabRecommend.addEventListener("click", () => {
    tabRecommend.classList.add("active");
    tabAllJobs.classList.remove("active");

    pageRecommend.classList.add("active");
    pageAllJobs.classList.remove("active");
  });

  tabAllJobs.addEventListener("click", () => {
    tabAllJobs.classList.add("active");
    tabRecommend.classList.remove("active");

    pageAllJobs.classList.add("active");
    pageRecommend.classList.remove("active");

    loadJobs(currentPage);
  });

  document.getElementById("btnViewMoreJobs")?.addEventListener("click", () => {
    tabAllJobs.click();

    window.scrollTo({
      top: 0,
      behavior: "smooth",
    });
  });

  async function loadJobs(page = 1) {
    showPlaceholder(jobsGrid, `Đang tải dữ liệu (Trang ${page})...`);

    try {
      // Backend tự sử dụng PAGE_SIZE mặc định
      const res = await fetch(`/api/jobs?page=${page}`);

      const data = await res.json();

      if (!res.ok) {
        throw new Error(data.detail || "Không thể tải danh sách công việc.");
      }

      const jobs = data.data || [];

      totalPages = data.total_pages || 1;
      currentPage = data.page || 1;

      document.getElementById("jobsTotalText").textContent =
        `Tổng cộng: ${data.total} việc làm`;

      document.getElementById("pageInfoText").textContent =
        `Trang ${currentPage} / ${totalPages}`;

      document.getElementById("btnPrevPage").disabled = currentPage <= 1;

      document.getElementById("btnNextPage").disabled =
        currentPage >= totalPages;

      if (jobs.length === 0) {
        return showPlaceholder(
          jobsGrid,
          "Không có công việc nào.",
          "state-empty",
        );
      }

      jobsGrid.innerHTML = jobs
        .map((job, index) => {
          const link = isValidHttpUrl(job.url)
            ? `
              <a
                href="${escapeHtml(job.url)}"
                target="_blank"
                rel="noopener noreferrer"
              >
                🔗 Xem chi tiết
              </a>
            `
            : "";

          return `
            <div
              class="job-card-item"
              style="animation-delay: ${index * 0.05}s"
            >
              <div>
                <div class="job-item-title">
                  💼 ${escapeHtml(job.title)}
                </div>

                <div class="job-item-meta">
                  <strong>🏢 Công ty:</strong>
                  ${escapeHtml(job.company)}
                </div>

                <div class="job-item-meta">
                  <strong>📍 Địa điểm:</strong>
                  ${escapeHtml(job.location)}
                </div>
              </div>

              <div class="job-item-footer">
                <span class="status-badge">
                  ${escapeHtml(getStatusLabel(job.status))}
                </span>

                ${link}
              </div>
            </div>
          `;
        })
        .join("");
    } catch (err) {
      showPlaceholder(
        jobsGrid,
        err.message || "Lỗi kết nối Server.",
        "state-error",
      );
    }
  }

  document.getElementById("btnPrevPage").addEventListener("click", () => {
    if (currentPage > 1) {
      loadJobs(currentPage - 1);
    }
  });

  document.getElementById("btnNextPage").addEventListener("click", () => {
    if (currentPage < totalPages) {
      loadJobs(currentPage + 1);
    }
  });

  // ==================== 3. CẬP NHẬT DỮ LIỆU (CRAWLER) ====================

  const btnUpdateJobs = document.getElementById("btnUpdateJobs");

  const updateStatusBanner = document.getElementById("updateStatusBanner");

  let pollInterval = null;

  if (btnUpdateJobs) {
    btnUpdateJobs.addEventListener("click", async () => {
      const originalText = btnUpdateJobs.textContent;

      btnUpdateJobs.disabled = true;
      btnUpdateJobs.textContent = "Đang cập nhật...";

      updateStatusBanner.className = "update-status-banner info";

      updateStatusBanner.textContent =
        "Hệ thống đang cào dữ liệu mới (Jobicy, Arbeitnow)... Vui lòng đợi.";

      updateStatusBanner.style.display = "block";

      try {
        const res = await fetch("/api/jobs/update", {
          method: "POST",
        });

        const data = await res.json();

        if (!res.ok) {
          throw new Error(data.detail || "Lỗi server");
        }

        // Tránh tạo nhiều polling interval
        if (pollInterval !== null) {
          clearInterval(pollInterval);
        }

        pollInterval = setInterval(async () => {
          try {
            const statusRes = await fetch("/api/jobs/update/status");

            const statusData = await statusRes.json();

            if (!statusRes.ok) {
              throw new Error(
                statusData.detail || "Không thể lấy trạng thái crawler.",
              );
            }

            if (!statusData.is_running) {
              clearInterval(pollInterval);
              pollInterval = null;

              btnUpdateJobs.disabled = false;
              btnUpdateJobs.textContent = originalText;

              if (statusData.last_error) {
                updateStatusBanner.className = "update-status-banner error";

                updateStatusBanner.textContent = `Lỗi: ${statusData.last_error}`;
              } else {
                const d = statusData.last_result || {};

                updateStatusBanner.className = "update-status-banner success";

                updateStatusBanner.textContent = `Cập nhật hoàn tất! Đã xử lý ${
                  d.saved_jobs || 0
                } công việc. Hiện có ${
                  d.active_jobs || 0
                } công việc đang tuyển.`;

                setTimeout(() => {
                  updateStatusBanner.style.display = "none";
                }, 5000);

                loadJobs(currentPage);
              }
            }
          } catch (err) {
            clearInterval(pollInterval);
            pollInterval = null;

            btnUpdateJobs.disabled = false;
            btnUpdateJobs.textContent = originalText;

            updateStatusBanner.className = "update-status-banner error";

            updateStatusBanner.textContent = `Lỗi kiểm tra trạng thái: ${err.message}`;
          }
        }, 2000);
      } catch (err) {
        btnUpdateJobs.disabled = false;
        btnUpdateJobs.textContent = originalText;

        updateStatusBanner.className = "update-status-banner error";

        updateStatusBanner.textContent = err.message;
      }
    });
  }
});
