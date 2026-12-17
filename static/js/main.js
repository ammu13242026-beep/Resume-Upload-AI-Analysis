/**
 * TalentAI Global UI Interactions:
 * - CSRF helper for fetch requests
 * - Lucide icon hydration
 * - Sticky navbar scroll effect
 * - Responsive mobile sidebar drawer
 * - Password visibility toggle (XSS-safe DOM)
 * - Progressive scroll-reveal entrance animations
 * - Animated KPI counters
 * - Submit loading state helper
 */

window.TalentAI = {
  getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") || "" : "";
  },
};

document.addEventListener("DOMContentLoaded", () => {
  if (window.lucide && typeof window.lucide.createIcons === "function") {
    window.lucide.createIcons();
  }

  // Navbar shadow on scroll
  const navbar = document.querySelector(".tai-navbar");
  if (navbar) {
    window.addEventListener("scroll", () => {
      navbar.classList.toggle("scrolled", window.scrollY > 12);
    });
  }

  // Dashboard / Admin sidebar mobile toggle
  const sidebar = document.getElementById("taiSidebar");
  const backdrop = document.getElementById("taiSidebarBackdrop");
  const openBtn = document.getElementById("taiSidebarToggle");
  if (sidebar && backdrop && openBtn) {
    const closeSidebar = () => {
      sidebar.classList.remove("open");
      backdrop.classList.remove("show");
    };
    openBtn.addEventListener("click", () => {
      sidebar.classList.toggle("open");
      backdrop.classList.toggle("show");
    });
    backdrop.addEventListener("click", closeSidebar);
  }

  // Password visibility toggle buttons (safe DOM icon creation)
  document.querySelectorAll("[data-toggle-password]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const targetId = btn.getAttribute("data-toggle-password");
      const input = document.getElementById(targetId);
      if (!input) return;
      const isPassword = input.type === "password";
      input.type = isPassword ? "text" : "password";
      btn.setAttribute("aria-label", isPassword ? "Hide password" : "Show password");

      const icon = document.createElement("i");
      icon.setAttribute("data-lucide", isPassword ? "eye-off" : "eye");
      icon.style.width = "17px";
      icon.style.height = "17px";
      btn.replaceChildren(icon);

      if (window.lucide && typeof window.lucide.createIcons === "function") {
        window.lucide.createIcons();
      }
    });
  });

  // Loading state on standard auth/contact forms
  document.querySelectorAll("form[data-loading-btn]").forEach((form) => {
    form.addEventListener("submit", () => {
      if (!form.checkValidity()) return;
      const btnId = form.getAttribute("data-loading-btn");
      const btn = document.getElementById(btnId);
      if (btn) {
        btn.disabled = true;
        const spinner = document.createElement("span");
        spinner.className = "spinner-border spinner-border-sm me-2";
        spinner.setAttribute("role", "status");
        spinner.setAttribute("aria-hidden", "true");
        btn.replaceChildren(spinner, document.createTextNode("Please wait..."));
      }
    });
  });

  // Progressive scroll-reveal animations (reveals visible AND already-passed sections)
  const revealItems = document.querySelectorAll(".reveal-on-scroll");
  const prefersReduced =
    window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (revealItems.length > 0 && !prefersReduced && "IntersectionObserver" in window) {
    document.documentElement.classList.add("tai-reveal-ready");
    const revealPassedOrVisible = () => {
      const cutoff = window.innerHeight + 80;
      revealItems.forEach((el) => {
        if (!el.classList.contains("is-visible") && el.getBoundingClientRect().top <= cutoff) {
          el.classList.add("is-visible");
        }
      });
    };

    const revealObs = new IntersectionObserver(
      (entries, obs) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            obs.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.05, rootMargin: "0px 0px 80px 0px" }
    );
    revealItems.forEach((el) => revealObs.observe(el));
    revealPassedOrVisible();
    window.addEventListener("scroll", revealPassedOrVisible, { passive: true });
    window.addEventListener("hashchange", revealPassedOrVisible);
  } else {
    revealItems.forEach((el) => el.classList.add("is-visible"));
  }

  // Animated counters for elements with [data-count-target]
  const counters = document.querySelectorAll("[data-count-target]");
  if (counters.length > 0 && "IntersectionObserver" in window) {
    const animateCounter = (el) => {
      const target = parseFloat(el.dataset.countTarget || "0");
      const suffix = el.dataset.countSuffix || "";
      const decimals = (el.dataset.countTarget || "").includes(".") ? 1 : 0;
      const duration = 1000;
      const start = performance.now();

      const step = (now) => {
        const progress = Math.min((now - start) / duration, 1);
        const eased = 1 - Math.pow(1 - progress, 3);
        const val = target * eased;
        el.textContent = decimals
          ? val.toFixed(decimals) + suffix
          : Math.round(val).toLocaleString() + suffix;
        if (progress < 1) requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    };

    const observer = new IntersectionObserver(
      (entries, obs) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            animateCounter(entry.target);
            obs.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.15 }
    );
    counters.forEach((el) => observer.observe(el));
  }
});
