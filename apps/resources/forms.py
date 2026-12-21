import hashlib
import os

import filetype
from django import forms

from apps.academic.models import Asignatura, Carrera

from .models import Archivo, Etiqueta, Recurso, Solicitud

ALLOWED_EXTENSIONS = {'.pdf', '.doc', '.docx', '.ppt', '.pptx', '.jpg', '.jpeg', '.png'}
MIME_PERMITIDOS_POR_EXTENSION = {
    '.pdf': {'application/pdf'},
    '.doc': {'application/msword'},
    '.docx': {'application/vnd.openxmlformats-officedocument.wordprocessingml.document'},
    '.ppt': {'application/vnd.ms-powerpoint'},
    '.pptx': {'application/vnd.openxmlformats-officedocument.presentationml.presentation'},
    '.jpg': {'image/jpeg'},
    '.jpeg': {'image/jpeg'},
    '.png': {'image/png'},
}
MAX_FILE_SIZE = 20 * 1024 * 1024
MAX_HEADER_BYTES = 8192

INPUT_CLASS = (
    "w-full rounded-lg border border-gray-300 px-3 py-2 "
    "focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-200"
)


def calcular_hash_sha256(uploaded_file):
    sha = hashlib.sha256()
    for chunk in uploaded_file.chunks():
        sha.update(chunk)
    uploaded_file.seek(0)
    return sha.hexdigest()


def detectar_tipo_mime(uploaded_file, extension):
    uploaded_file.seek(0)
    cabecera = uploaded_file.read(MAX_HEADER_BYTES)
    uploaded_file.seek(0)

    tipo = filetype.guess(cabecera)
    if tipo is None:
        raise forms.ValidationError(
            'No se pudo verificar el tipo real del archivo. '
            'Asegúrate de que no esté dañado.'
        )

    extension_detectada = 'jpg' if tipo.extension == 'jpeg' else tipo.extension
    extension_solicitada = 'jpg' if extension == '.jpeg' else extension.lstrip('.')
    if extension_detectada != extension_solicitada:
        raise forms.ValidationError(
            'El contenido del archivo no coincide con su extensión.'
        )

    if tipo.mime not in MIME_PERMITIDOS_POR_EXTENSION[extension]:
        raise forms.ValidationError(
            'El tipo real del archivo no está permitido.'
        )
    return tipo.mime


class SolicitudForm(forms.ModelForm):
    titulo = forms.CharField(
        label='Título',
        max_length=200,
        widget=forms.TextInput(attrs={'class': INPUT_CLASS}),
        error_messages={'required': 'Escribe un título para la solicitud.'},
    )
    descripcion = forms.CharField(
        label='Descripción',
        widget=forms.Textarea(attrs={'class': INPUT_CLASS, 'rows': 4}),
        error_messages={'required': 'Describe qué material estás buscando.'},
    )
    asignatura = forms.ModelChoiceField(
        label='Asignatura',
        queryset=Asignatura.objects.none(),
        empty_label='Selecciona una asignatura',
        widget=forms.Select(attrs={'class': INPUT_CLASS}),
        error_messages={'required': 'Selecciona una asignatura.'},
    )

    class Meta:
        model = Solicitud
        fields = ['titulo', 'descripcion', 'asignatura']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['asignatura'].queryset = (
            Asignatura.objects
            .filter(activa=True)
            .select_related('ano', 'ano__carrera')
            .order_by('ano__carrera__nombre', 'ano__numero', 'nombre')
        )


class RecursoForm(forms.ModelForm):
    archivo = forms.FileField(label='Archivo', required=True)
    carrera = forms.CharField(
        label='Carrera',
        required=False,
        widget=forms.Select(attrs={'class': INPUT_CLASS}),
    )
    confirmar_duplicado = forms.BooleanField(
        label='Confirmo que quiero publicar un archivo duplicado',
        required=False,
    )
    etiquetas = forms.ModelMultipleChoiceField(
        label='Etiquetas',
        queryset=Etiqueta.objects.all(),
        required=False,
        widget=forms.SelectMultiple(attrs={'class': INPUT_CLASS, 'size': 4}),
    )

    class Meta:
        model = Recurso
        fields = [
            'titulo',
            'descripcion',
            'tipo',
            'asignatura',
            'curso_academico',
            'url_externa',
        ]
        widgets = {
            'titulo': forms.TextInput(attrs={'class': INPUT_CLASS}),
            'descripcion': forms.Textarea(attrs={'class': INPUT_CLASS, 'rows': 4}),
            'tipo': forms.Select(attrs={'class': INPUT_CLASS}),
            'asignatura': forms.Select(attrs={'class': INPUT_CLASS}),
            'curso_academico': forms.TextInput(
                attrs={'class': INPUT_CLASS, 'placeholder': 'Ej: 2024-2025'}
            ),
            'url_externa': forms.URLInput(
                attrs={
                    'class': INPUT_CLASS,
                    'placeholder': 'https://www.youtube.com/watch?v=...',
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.hash_calculado = None
        self.tipo_mime_detectado = None
        self.duplicado_confirmado = False
        self.fields['titulo'].required = True
        self.fields['tipo'].required = True
        self.fields['asignatura'].required = True
        self.fields['archivo'].required = True
        self.fields['asignatura'].queryset = Asignatura.objects.filter(activa=True).select_related(
            'ano', 'ano__carrera'
        ).order_by('ano__carrera__nombre', 'ano__numero', 'nombre')
        if self.instance and self.instance.pk and not self.is_bound:
            self.fields['etiquetas'].initial = self.instance.etiquetas.all()
        self.fields['carrera'].widget.choices = [('', 'Selecciona una carrera')] + [
            (str(c.pk), c.nombre)
            for c in Carrera.objects.filter(activa=True).order_by('nombre')
        ]

        asignaturas = list(self.fields['asignatura'].queryset)
        opciones_agrupadas = []
        carrera_actual = None
        for asignatura in asignaturas:
            nombre_carrera = asignatura.ano.carrera.nombre
            if nombre_carrera != carrera_actual:
                opciones_agrupadas.append((nombre_carrera, []))
                carrera_actual = nombre_carrera
            opciones_agrupadas[-1][1].append(
                (asignatura.pk, f'{asignatura.nombre} ({asignatura.ano.numero}º año)')
            )
        self.fields['asignatura'].choices = [
            ('', 'Selecciona una asignatura'),
        ] + opciones_agrupadas

        if self.is_bound:
            asignatura_seleccionada = self.data.get('asignatura', '')
        elif self.instance and self.instance.pk:
            asignatura_seleccionada = self.instance.asignatura_id
        else:
            asignatura_seleccionada = self.initial.get('asignatura', '')
        self.fields['asignatura'].widget.attrs['data-selected'] = (
            str(asignatura_seleccionada) if asignatura_seleccionada else ''
        )

        tipo = ''
        if self.is_bound:
            tipo = self.data.get('tipo', '')
        elif self.instance and self.instance.pk:
            tipo = self.instance.tipo
        else:
            tipo = self.initial.get('tipo', '')
        if tipo == Recurso.Tipo.VIDEOCLASE:
            self.fields['archivo'].required = False

        self.order_fields(
            [
                'titulo',
                'descripcion',
                'tipo',
                'carrera',
                'asignatura',
                'curso_academico',
                'etiquetas',
                'url_externa',
                'archivo',
                'confirmar_duplicado',
            ]
        )
        self.fields['archivo'].widget.attrs.update({'class': INPUT_CLASS})
        self.fields['confirmar_duplicado'].widget.attrs.update(
            {'class': 'h-4 w-4 rounded border-gray-300 text-blue-600'}
        )

    def clean_titulo(self):
        titulo = (self.cleaned_data.get('titulo') or '').strip()
        if not titulo:
            raise forms.ValidationError('Este campo es obligatorio.')
        if len(titulo) < 5:
            raise forms.ValidationError('El título debe tener al menos 5 caracteres.')
        return titulo

    def clean_archivo(self):
        if self.is_bound and self.data.get('tipo') == Recurso.Tipo.VIDEOCLASE:
            return None
        archivo = self.cleaned_data.get('archivo')
        if not archivo:
            return None
        ext = os.path.splitext(archivo.name)[1].lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise forms.ValidationError(
                'Extensión no permitida. Usa: .pdf, .doc, .docx, .ppt, .pptx, .jpg, .jpeg, .png.'
            )
        if archivo.size > MAX_FILE_SIZE:
            raise forms.ValidationError('El archivo supera el tamaño máximo de 20 MB.')
        self.tipo_mime_detectado = detectar_tipo_mime(archivo, ext)
        return archivo

    def clean(self):
        cleaned_data = super().clean()
        tipo = cleaned_data.get('tipo')
        archivo = cleaned_data.get('archivo')
        url_externa = (cleaned_data.get('url_externa') or '').strip()
        cleaned_data['url_externa'] = url_externa

        if tipo == Recurso.Tipo.VIDEOCLASE:
            if not url_externa:
                self.add_error('url_externa', 'La videoclase necesita un enlace.')
            cleaned_data['archivo'] = None
            return cleaned_data

        if url_externa:
            self.add_error(
                'url_externa',
                'Solo las videoclases pueden tener un enlace externo.',
            )

        if not archivo:
            if not (self.instance and self.instance.pk):
                self.add_error('archivo', 'Este campo es obligatorio.')
            return cleaned_data

        hash_sha256 = calcular_hash_sha256(archivo)
        self.hash_calculado = hash_sha256
        duplicados = Archivo.objects.filter(hash_sha256=hash_sha256)
        if self.instance and self.instance.pk:
            duplicados = duplicados.exclude(recurso_id=self.instance.pk)
        if duplicados.exists():
            if cleaned_data.get('confirmar_duplicado'):
                self.duplicado_confirmado = True
            else:
                self.add_error(
                    'confirmar_duplicado',
                    'Ya existe un archivo idéntico en el sistema. '
                    'Marca la casilla si deseas publicarlo igualmente.',
                )
        return cleaned_data
