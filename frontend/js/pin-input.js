export function renderPinBoxes(container, { autofocus = false, onEnter, onComplete } = {}) {
  container.innerHTML = `
    <div class="pin-boxes">
      ${Array.from({ length: 6 })
        .map((_, i) => `<input type="password" inputmode="numeric" maxlength="1" class="pin-box" data-index="${i}">`)
        .join("")}
    </div>
  `;
  const boxes = Array.from(container.querySelectorAll(".pin-box"));

  const checkComplete = () => {
    if (onComplete && boxes.every((box) => box.value)) onComplete();
  };

  boxes.forEach((box, i) => {
    box.addEventListener("input", () => {
      box.value = box.value.replace(/\D/g, "").slice(-1);
      if (box.value && i < boxes.length - 1) {
        boxes[i + 1].focus();
      }
      checkComplete();
    });
    box.addEventListener("keydown", (e) => {
      if (e.key === "Backspace" && !box.value && i > 0) {
        boxes[i - 1].focus();
      } else if (e.key === "Enter" && onEnter) {
        e.preventDefault();
        onEnter();
      }
    });
    box.addEventListener("paste", (e) => {
      const text = (e.clipboardData || window.clipboardData).getData("text").replace(/\D/g, "");
      if (!text) return;
      e.preventDefault();
      text
        .slice(0, boxes.length)
        .split("")
        .forEach((digit, idx) => {
          boxes[idx].value = digit;
        });
      boxes[Math.min(text.length, boxes.length - 1)].focus();
      checkComplete();
    });
  });

  if (autofocus) boxes[0].focus();
}

export function readPinBoxes(container) {
  return Array.from(container.querySelectorAll(".pin-box"))
    .map((box) => box.value)
    .join("");
}

export function clearPinBoxes(container) {
  const boxes = Array.from(container.querySelectorAll(".pin-box"));
  boxes.forEach((box) => (box.value = ""));
  boxes[0].focus();
}
