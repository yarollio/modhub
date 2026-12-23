// Подтверждение опасных действий и предпросмотр загружаемого изображения.
document.addEventListener('submit', function (e) {
  var msg = e.target.getAttribute('data-confirm');
  if (msg && !window.confirm(msg)) { e.preventDefault(); }
});
var input = document.getElementById('image-input');
if (input) {
  input.addEventListener('change', function () {
    var preview = document.getElementById('image-preview');
    var file = input.files && input.files[0];
    if (file && file.type.indexOf('image/') === 0) {
      preview.src = URL.createObjectURL(file);
      preview.hidden = false;
    } else { preview.hidden = true; }
  });
}
