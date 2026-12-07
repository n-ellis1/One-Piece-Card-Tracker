from django import forms

from .models import TradeMessage


class TradeMessageForm(forms.Form):
    """One plain-text message for a trade's thread."""

    text = forms.CharField(
        label="Message",
        # strip=True (the default) turns a whitespace-only message into an empty one.
        widget=forms.Textarea(attrs={"rows": 4, "maxlength": TradeMessage.MAX_LENGTH}),
        help_text="Text only, up to 1,000 characters. Only you and the other collector see it.",
        error_messages={"required": "Write a message before sending."},
    )

    def clean_text(self):
        # Browsers send line breaks as \r\n but count them as one character, so
        # count them the same way here.
        text = self.cleaned_data["text"].replace("\r\n", "\n").replace("\r", "\n")
        if len(text) > TradeMessage.MAX_LENGTH:
            raise forms.ValidationError(
                f"A message can be at most 1,000 characters. Yours has {len(text):,}.",
                code="too_long",
            )
        return text


class CancelTradeForm(forms.Form):
    """The reason for cancelling a trade, posted in the thread."""

    MAX_LENGTH = 500

    reason = forms.CharField(
        label="Reason for cancelling",
        widget=forms.Textarea(attrs={"rows": 3, "maxlength": MAX_LENGTH}),
        help_text="Required, up to 500 characters. Only you and the other collector see it.",
        error_messages={"required": "Give a reason for cancelling the trade."},
    )

    def clean_reason(self):
        reason = self.cleaned_data["reason"].replace("\r\n", "\n").replace("\r", "\n")
        if len(reason) > self.MAX_LENGTH:
            raise forms.ValidationError(
                f"A reason can be at most 500 characters. Yours has {len(reason):,}.",
                code="too_long",
            )
        return reason
