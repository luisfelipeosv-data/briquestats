from __future__ import annotations

from django import forms


class PhotoSquareWidget(forms.ClearableFileInput):
    """Upload de foto com prévia quadrada e área de arrastar."""

    template_name = "inventory/widgets/photo_square.html"
    clear_checkbox_label = "Remover foto"
    initial_text = "Foto atual"
    input_text = "Trocar foto"
