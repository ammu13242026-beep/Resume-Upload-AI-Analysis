/**
 * Reusable Chart.js visualizers aligned to TalentAI brand palette.
 */

window.TalentCharts = {
  palette: [
    "#7C3AED",
    "#06B6D4",
    "#172554",
    "#10B981",
    "#F59E0B",
    "#8B5CF6",
    "#0EA5E9",
    "#EC4899",
  ],

  barChart(canvasId, labels, data, label = "Count", color = "#7C3AED") {
    const el = document.getElementById(canvasId);
    if (!el || typeof Chart === "undefined") return null;
    return new Chart(el, {
      type: "bar",
      data: {
        labels,
        datasets: [
          {
            label,
            data,
            backgroundColor: color,
            borderRadius: 8,
            maxBarThickness: 38,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          y: { beginAtZero: true, ticks: { precision: 0 } },
          x: { grid: { display: false } },
        },
      },
    });
  },

  lineChart(canvasId, labels, data, label = "Score", color = "#06B6D4") {
    const el = document.getElementById(canvasId);
    if (!el || typeof Chart === "undefined") return null;
    return new Chart(el, {
      type: "line",
      data: {
        labels,
        datasets: [
          {
            label,
            data,
            borderColor: color,
            backgroundColor: "rgba(6, 182, 212, 0.14)",
            fill: true,
            tension: 0.35,
            pointRadius: 4,
            pointBackgroundColor: "#7C3AED",
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          y: { beginAtZero: true, ticks: { precision: 0 } },
          x: { grid: { display: false } },
        },
      },
    });
  },

  doughnutChart(canvasId, labels, data, colors = null) {
    const el = document.getElementById(canvasId);
    if (!el || typeof Chart === "undefined") return null;
    return new Chart(el, {
      type: "doughnut",
      data: {
        labels,
        datasets: [
          {
            data,
            backgroundColor: colors || this.palette.slice(0, labels.length),
            borderWidth: 2,
            borderColor: "#ffffff",
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "66%",
        plugins: {
          legend: {
            position: "bottom",
            labels: { boxWidth: 12, padding: 14, usePointStyle: true },
          },
        },
      },
    });
  },

  radarScoreChart(canvasId, impact, brevity, style, softSkills) {
    const el = document.getElementById(canvasId);
    if (!el || typeof Chart === "undefined") return null;
    return new Chart(el, {
      type: "radar",
      data: {
        labels: ["Impact (35%)", "Brevity (20%)", "Style (25%)", "Soft Skills (20%)"],
        datasets: [
          {
            label: "Component Score",
            data: [impact, brevity, style, softSkills],
            backgroundColor: "rgba(124, 58, 237, 0.20)",
            borderColor: "#7C3AED",
            pointBackgroundColor: "#06B6D4",
            pointBorderColor: "#172554",
            borderWidth: 2,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          r: {
            min: 0,
            max: 100,
            ticks: { stepSize: 25, backdropColor: "transparent" },
          },
        },
        plugins: { legend: { display: false } },
      },
    });
  },
};
