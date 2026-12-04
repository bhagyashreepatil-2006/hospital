document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-confirm]");
  if (button && !window.confirm(button.dataset.confirm)) event.preventDefault();
});

document.querySelectorAll("input[type=date]").forEach((input) => {
  input.max = "2100-12-31";
});
