/**
 * Component: Barcode Fallback Modal & Policy Guardrails.
 */

export class BarcodeModalComponent {
  constructor(onSuccessCallback) {
    this.modal = document.getElementById("barcodeModal");
    this.input = document.getElementById("barcodeInput");
    this.feedback = document.getElementById("barcodeFeedback");
    this.btnOpen = document.getElementById("btnBarcodeFallback");
    this.btnClose = document.getElementById("btnCloseBarcodeModal");
    this.btnCancel = document.getElementById("btnCancelBarcode");
    this.btnSubmit = document.getElementById("btnSubmitBarcode");
    this.onSuccess = onSuccessCallback;

    this._bindEvents();
  }

  _bindEvents() {
    this.btnOpen?.addEventListener("click", () => this.open());
    this.btnClose?.addEventListener("click", () => this.close());
    this.btnCancel?.addEventListener("click", () => this.close());
    this.btnSubmit?.addEventListener("click", () => this.submit());

    this.input?.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.code === "NumpadEnter") {
        e.preventDefault();
        e.stopPropagation();
        this.submit();
      } else if (e.key === "Escape") {
        e.preventDefault();
        e.stopPropagation();
        this.close();
      }
    });
  }

  isOpen() {
    return Boolean(this.modal && this.modal.style.display === "flex");
  }

  open() {
    if (this.btnOpen.disabled) return;
    this.modal.style.display = "flex";
    this.input.value = "";
    this.feedback.style.display = "none";
    this.input.focus();
  }

  close() {
    this.modal.style.display = "none";
    this.feedback.style.display = "none";
    this.input?.blur();
  }

  async submit() {
    const val = this.input.value.trim();
    if (!val) {
      this._showError("Please enter or scan a valid student barcode.");
      return;
    }

    try {
      const resp = await fetch("/api/v1/kiosk/barcode", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          barcode_payload: val,
          student_id: val,
          student_name: val,
        }),
      });

      const data = await resp.json();
      if (!resp.ok) {
        this._showError(data.detail || "Barcode submission failed.");
        return;
      }

      this.close();
      if (this.onSuccess) {
        this.onSuccess(data);
      }
    } catch (err) {
      this._showError(`Network connection error: ${err.message}`);
    }
  }

  _showError(msg) {
    this.feedback.textContent = msg;
    this.feedback.style.display = "block";
  }
}
