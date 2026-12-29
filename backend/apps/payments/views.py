"""Standalone payment card iframe view (BR-PAY-01 & BR-PAY-02)."""

from django.http import HttpRequest, HttpResponse
from django.views.decorators.clickjacking import xframe_options_sameorigin

CARD_FRAME_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Fjellbo Test Payment Card</title>
  <style>
    * { box-sizing: border-box; }
    body {
      margin: 0;
      padding: 16px;
      font-family: system-ui, -apple-system, sans-serif;
      color: #1c1917;
      background: #ffffff;
    }
    .notice {
      background: #fef3c7;
      border: 1px solid #f59e0b;
      color: #92400e;
      padding: 8px 12px;
      border-radius: 6px;
      font-size: 0.875rem;
      font-weight: 600;
      margin-bottom: 12px;
    }
    .field { display: flex; flex-direction: column; gap: 4px; margin-bottom: 12px; }
    .row { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
    label { font-size: 0.875rem; font-weight: 500; }
    input {
      font: inherit;
      font-size: 1rem;
      padding: 10px 12px;
      min-height: 44px;
      border: 1px solid #78716c;
      border-radius: 6px;
    }
    input:focus-visible, button:focus-visible {
      outline: 3px solid #0f766e;
      outline-offset: 2px;
    }
    button {
      width: 100%;
      min-height: 44px;
      background: #0f766e;
      color: #ffffff;
      border: none;
      border-radius: 6px;
      font: inherit;
      font-weight: 600;
      cursor: pointer;
    }
    button:hover { background: #115e59; }
    .error { color: #b91c1c; font-size: 0.875rem; margin-bottom: 8px; }
    .ok { color: #047857; font-size: 0.875rem; margin-bottom: 8px; font-weight: 500; }
  </style>
</head>
<body>
  <div class="notice" role="note">
    Test payments only — fictional cards 4000 0000 0000 0001..0005
  </div>
  <form id="card-form" novalidate>
    <div id="status" aria-live="polite"></div>
    <div class="field">
      <label for="card-number">Card number</label>
      <input id="card-number" name="card_number" type="text" inputmode="numeric"
             autocomplete="cc-number" placeholder="4000 0000 0000 0001" required />
    </div>
    <div class="row">
      <div class="field">
        <label for="card-expiry">Expiry (MM/YY)</label>
        <input id="card-expiry" name="expiry" type="text" inputmode="numeric"
               autocomplete="cc-exp" placeholder="12/29" required />
      </div>
      <div class="field">
        <label for="card-cvc">CVC</label>
        <input id="card-cvc" name="cvc" type="text" inputmode="numeric"
               autocomplete="cc-csc" placeholder="123" maxlength="4" required />
      </div>
    </div>
    <button type="submit" id="tokenize-btn">Confirm card details</button>
  </form>
  <script>
    function getCsrf() {
      const m = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/);
      return m ? decodeURIComponent(m[1]) : "";
    }
    const form = document.getElementById("card-form");
    const statusEl = document.getElementById("status");
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      statusEl.textContent = "";
      statusEl.className = "";
      const card_number = document.getElementById("card-number").value;
      const expiry = document.getElementById("card-expiry").value;
      const cvc = document.getElementById("card-cvc").value;
      try {
        const res = await fetch("/api/payments/tokenize", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CSRFToken": getCsrf(),
          },
          body: JSON.stringify({ card_number, expiry, cvc }),
        });
        const data = await res.json();
        if (!res.ok) {
          statusEl.className = "error";
          statusEl.textContent = data.message || "Invalid test card.";
          return;
        }
        statusEl.className = "ok";
        statusEl.textContent = "Card ending in " + data.card_last4 + " ready.";
        window.parent.postMessage(
          {
            type: "fjellbo:card-token",
            token: data.token,
            card_last4: data.card_last4,
            requires_3ds: data.requires_3ds,
          },
          window.location.origin
        );
      } catch (_err) {
        statusEl.className = "error";
        statusEl.textContent = "Could not tokenize card. Please try again.";
      }
    });
  </script>
</body>
</html>
"""


@xframe_options_sameorigin
def card_frame(request: HttpRequest) -> HttpResponse:
    """Serve the isolated same-origin payment card form iframe (BR-PAY-01)."""
    return HttpResponse(CARD_FRAME_HTML, content_type="text/html; charset=utf-8")
