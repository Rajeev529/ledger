// Auto-logout warning: session expires after 30 min idle (server-enforced via SESSION_COOKIE_AGE).
// This just warns the client a minute before so the user isn't surprised.
(function () {
  const SESSION_MINUTES = 30;
  const WARN_BEFORE_MS = 60 * 1000; // warn 1 min before expiry
  const totalMs = SESSION_MINUTES * 60 * 1000;

  if (document.body.dataset.authenticated === "true") {
    setTimeout(function () {
      alert("Your session will expire in 1 minute due to inactivity. Click OK and refresh to stay logged in.");
    }, totalMs - WARN_BEFORE_MS);
  }
})();

// Simple flash-message auto-dismiss
document.addEventListener("DOMContentLoaded", function () {
  document.querySelectorAll(".alert").forEach(function (el) {
    setTimeout(function () { el.style.display = "none"; }, 5000);
  });
});
