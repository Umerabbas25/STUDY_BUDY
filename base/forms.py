from django import forms

from .models import Room, Topics, get_or_create_topic

OTHER_TOPIC = 'other'


class TopicChoiceField(forms.ModelChoiceField):
    """A topic select that understands the client-side "Other" option."""

    def to_python(self, value):
        if value == OTHER_TOPIC:
            return None
        return super().to_python(value)


class RoomForm(forms.ModelForm):
    topic = TopicChoiceField(
        queryset=Topics.objects.all(),
        required=False,
        label='Topic',
        empty_label='Choose a topic',
    )
    new_topic = forms.CharField(
        max_length=200,
        required=False,
        label='Or add your own topic',
        help_text="Pick a listed topic, or choose “Other” and type a new one.",
        widget=forms.TextInput(attrs={
            'placeholder': 'e.g. Rust systems programming',
        }),
    )

    class Meta:
        model = Room
        fields = ['name', 'topic', 'new_topic', 'description']
        labels = {
            'name': 'Room name',
            'description': 'Description',
        }
        widgets = {
            'name': forms.TextInput(attrs={
                'placeholder': 'e.g. Mastering Django REST APIs',
                'autofocus': True,
            }),
            'description': forms.Textarea(attrs={
                'rows': 5,
                'placeholder': 'What will you study here? Add goals, a schedule or useful resources…',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        choices = list(self.fields['topic'].widget.choices)
        choices.append((OTHER_TOPIC, 'Other — type a new topic'))
        self.fields['topic'].widget.choices = choices
        self.fields['description'].required = False

    def clean(self):
        data = super().clean()
        topic = data.get('topic')
        new_topic = (data.get('new_topic') or '').strip()

        if topic and new_topic:
            self.add_error(
                'topic', 'Choose a listed topic or type a new one, not both.'
            )
        elif not topic and not new_topic:
            self.add_error('topic', 'Choose a topic or type a new one.')

        return data

    def save(self, commit=True):
        room = super().save(commit=False)
        new_topic = (self.cleaned_data.get('new_topic') or '').strip()
        if new_topic:
            room.topic = get_or_create_topic(new_topic)
        if commit:
            room.save()
        return room
