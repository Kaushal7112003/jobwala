/* ==========================================================================
   Jobwala Modern UI Interactions
   ========================================================================== */
(() => {
  "use strict";

  const navbar = document.querySelector(".navbar");
  if (navbar) {
    const onScroll = () => {
      navbar.classList.toggle("jw-scrolled", window.scrollY > 18);
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
  }

  // Reveal cards smoothly on scroll
  const revealEls = document.querySelectorAll(".jw-reveal");
  if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (!entry.isIntersecting) return;
          entry.target.classList.add("jw-visible");
          observer.unobserve(entry.target);
        });
      },
      { threshold: 0.1 }
    );
    revealEls.forEach((el) => observer.observe(el));
  } else {
    revealEls.forEach((el) => el.classList.add("jw-visible"));
  }

  // Bookmark / Save Job Toggle persisted in localStorage
  const savedIds = new Set(JSON.parse(localStorage.getItem("jobwala_saved_jobs") || "[]"));
  document.querySelectorAll(".jw-fav-btn").forEach((btn) => {
    const jobId = btn.dataset.jobId;
    if (jobId && savedIds.has(jobId)) {
      btn.classList.add("saved");
    }

    btn.addEventListener("click", (e) => {
      e.preventDefault();
      if (!jobId) return;
      if (savedIds.has(jobId)) {
        savedIds.delete(jobId);
        btn.classList.remove("saved");
      } else {
        savedIds.add(jobId);
        btn.classList.add("saved");
      }
      localStorage.setItem("jobwala_saved_jobs", JSON.stringify([...savedIds]));
    });
  });
})();
