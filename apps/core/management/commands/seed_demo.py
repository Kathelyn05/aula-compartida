from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.resources.models import Recurso

UNIVERSIDAD_NOMBRE = 'Universidad Central "Marta Abreu" de Las Villas'
UNIVERSIDAD_SIGLAS = 'UCLV'
DEMO_PREFIX = '[Demo] '

CARRERAS = [
    # Facultad de Ciencias Agropecuarias
    ('Agronomía', 'AGR'),
    ('Ingeniería Agrícola', 'IAG'),
    ('Biología', 'BIO'),
    ('Medicina Veterinaria y Zootecnia', 'MVZ'),
    # Facultad de Ciencias Económicas
    ('Economía', 'ECO'),
    ('Contabilidad y Finanzas', 'CON'),
    ('Turismo', 'TUR'),
    # Facultad de Ciencias Sociales
    ('Derecho', 'DER'),
    ('Psicología', 'PSI'),
    ('Sociología', 'SOC'),
    ('Gestión Sociocultural para el Desarrollo', 'GSD'),
    # Facultad de Humanidades
    ('Comunicación Social', 'COM'),
    ('Lengua Inglesa', 'LEN'),
    ('Letras', 'LET'),
    ('Periodismo', 'PER'),
    # Facultad de Ingeniería Mecánica e Industrial
    ('Ingeniería Industrial', 'IND'),
    ('Ingeniería Mecánica', 'MEC'),
    # Facultad de Ingeniería Eléctrica
    ('Ingeniería Eléctrica', 'IEL'),
    ('Ingeniería en Automática', 'IAU'),
    ('Ingeniería en Telecomunicaciones y Electrónica', 'ITE'),
    ('Ingeniería Biomédica', 'IBM'),
    # Facultad de Matemática, Física y Computación
    ('Ingeniería Informática', 'INF'),
    ('Ciencias de la Computación', 'CCO'),
    ('Licenciatura en Física', 'FIS'),
    # Facultad de Química y Farmacia
    ('Ciencias Farmacéuticas', 'FAR'),
    ('Ingeniería Química', 'IQU'),
    # Facultad de Construcciones
    ('Arquitectura y Urbanismo', 'ARQ'),
    ('Ingeniería Civil', 'ICI'),
]

ASIGNATURAS = {
    'INF': {
        1: ['Álgebra Lineal', 'Cálculo I', 'Programación I', 'Física I'],
        2: [
            'Estructuras de Datos',
            'Bases de Datos I',
            'Arquitectura de Computadoras',
        ],
        3: [
            'Ingeniería de Software',
            'Redes de Computadoras',
            'Sistemas Operativos',
        ],
        4: [
            'Inteligencia Artificial',
            'Compilación',
            'Seguridad Informática',
        ],
    },
    'CCO': {
        1: ['Cálculo I', 'Álgebra', 'Introducción a la Computación'],
        2: ['Estructuras de Datos', 'Análisis Numérico'],
        3: ['Teoría de Autómatas', 'Bases de Datos'],
    },
    'ITE': {
        1: ['Cálculo I', 'Física I', 'Circuitos Eléctricos'],
        2: ['Electrónica Analógica', 'Señales y Sistemas'],
        3: ['Comunicaciones Digitales', 'Redes de Área Local'],
    },
    'IAG': {
        3: [
            'Maquinaria Agrícola II',
            'Ingeniería Agrícola II',
            'Fuentes Energéticas',
            'Sistemas de Riego y Drenaje',
        ],
        4: ['Operación de Sistemas de IA', 'Mantenimiento y Reparación'],
    },
}

RECURSOS_DEMO = [
    {
        'titulo': 'Álgebra Lineal - Resumen de vectores y matrices',
        'descripcion': 'Resumen de los conceptos fundamentales de vectores y matrices.',
        'tipo': Recurso.Tipo.APUNTE,
        'carrera': 'INF',
        'ano': 1,
        'asignatura': 'Álgebra Lineal',
    },
    {
        'titulo': 'Examen parcial de Cálculo I',
        'descripcion': 'Examen de ejemplo con ejercicios de límites y derivadas.',
        'tipo': Recurso.Tipo.EXAMEN,
        'carrera': 'INF',
        'ano': 1,
        'asignatura': 'Cálculo I',
    },
    {
        'titulo': 'Ejercicios resueltos de Estructuras de Datos',
        'descripcion': 'Colección de ejercicios resueltos sobre listas, pilas y colas.',
        'tipo': Recurso.Tipo.EJERCICIO,
        'carrera': 'INF',
        'ano': 2,
        'asignatura': 'Estructuras de Datos',
    },
    {
        'titulo': 'Introducción a los Sistemas Operativos',
        'descripcion': 'Material de apoyo para el estudio de los sistemas operativos.',
        'tipo': Recurso.Tipo.LIBRO,
        'carrera': 'INF',
        'ano': 3,
        'asignatura': 'Sistemas Operativos',
    },
    {
        'titulo': 'Videoclase: Comunicaciones Digitales',
        'descripcion': 'Videoclase introductoria sobre modulación y transmisión digital.',
        'tipo': Recurso.Tipo.VIDEOCLASE,
        'carrera': 'ITE',
        'ano': 3,
        'asignatura': 'Comunicaciones Digitales',
        'url_externa': 'https://example.com/videoclase-comunicaciones',
    },
    {
        'titulo': 'Análisis Numérico - Métodos básicos',
        'descripcion': 'Apunte sobre métodos numéricos para la resolución de ecuaciones.',
        'tipo': Recurso.Tipo.APUNTE,
        'carrera': 'CCO',
        'ano': 2,
        'asignatura': 'Análisis Numérico',
    },
]


class Command(BaseCommand):
    help = 'Crea datos de demostración de la UCLV de forma idempotente.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--clear',
            action='store_true',
            help='Elimina los datos de demo creados por este comando antes de recrearlos.',
        )

    def handle(self, *args, **options):
        with transaction.atomic():
            if options['clear']:
                self._clear_demo_data()

            universidad, creada = Universidad.objects.get_or_create(
                nombre=UNIVERSIDAD_NOMBRE,
                defaults={
                    'siglas': UNIVERSIDAD_SIGLAS,
                    'pais': 'Cuba',
                    'ciudad': 'Santa Clara',
                    'activa': True,
                },
            )
            if creada:
                self.stdout.write(
                    self.style.SUCCESS(f'Creada universidad {universidad.nombre}')
                )
            else:
                self.stdout.write(f'Ya existía universidad {universidad.nombre}')

            carreras = {}
            for nombre, codigo in CARRERAS:
                carrera, creada = Carrera.objects.get_or_create(
                    universidad=universidad,
                    nombre=nombre,
                    defaults={'codigo': codigo, 'activa': True},
                )
                carreras[codigo] = carrera
                if creada:
                    self.stdout.write(
                        self.style.SUCCESS(f'Creada carrera {nombre} ({codigo})')
                    )
                else:
                    self.stdout.write(f'Ya existía carrera {nombre} ({codigo})')

            anos = {}
            for codigo, carrera in carreras.items():
                creados = 0
                existentes = 0
                for numero in range(1, 6):
                    ano, creado = AnoAcademico.objects.get_or_create(
                        carrera=carrera,
                        numero=numero,
                        defaults={'nombre': f'{numero}º año'},
                    )
                    anos[(codigo, numero)] = ano
                    if creado:
                        creados += 1
                    else:
                        existentes += 1
                self.stdout.write(
                    f'Años de {carrera.nombre}: {creados} creados, '
                    f'{existentes} existentes.'
                )

            asignaturas = {}
            for codigo, por_ano in ASIGNATURAS.items():
                for numero, nombres in por_ano.items():
                    ano = anos[(codigo, numero)]
                    for nombre in nombres:
                        asignatura, creada = Asignatura.objects.get_or_create(
                            ano=ano,
                            nombre=nombre,
                            defaults={'codigo': '', 'activa': True},
                        )
                        asignaturas[(codigo, numero, nombre)] = asignatura
                        if creada:
                            self.stdout.write(
                                self.style.SUCCESS(
                                    f'Creada asignatura {nombre} '
                                    f'({codigo}, {numero}º año)'
                                )
                            )
                        else:
                            self.stdout.write(
                                f'Ya existía asignatura {nombre} '
                                f'({codigo}, {numero}º año)'
                            )

            usuario = (
                get_user_model()
                .objects
                .filter(is_superuser=True)
                .order_by('pk')
                .first()
            )
            if usuario is None:
                self.stdout.write(
                    self.style.WARNING(
                        'No hay superusuarios. Crea uno con createsuperuser.'
                    )
                )
                self._print_summary(universidad)
                return

            for datos in RECURSOS_DEMO:
                asignatura = asignaturas[
                    (datos['carrera'], datos['ano'], datos['asignatura'])
                ]
                titulo = f"{DEMO_PREFIX}{datos['titulo']}"
                recurso, creado = Recurso.objects.get_or_create(
                    titulo=titulo,
                    asignatura=asignatura,
                    defaults={
                        'descripcion': datos['descripcion'],
                        'tipo': datos['tipo'],
                        'autor': usuario,
                        'estado': Recurso.Estado.APROBADO,
                        'url_externa': datos.get('url_externa', ''),
                    },
                )
                if creado:
                    self.stdout.write(
                        self.style.SUCCESS(f'Creado recurso: {recurso.titulo}')
                    )
                else:
                    self.stdout.write(f'Ya existía recurso: {recurso.titulo}')

            self._print_summary(universidad)

    def _print_summary(self, universidad):
        carreras = Carrera.objects.filter(universidad=universidad).count()
        anos = AnoAcademico.objects.filter(carrera__universidad=universidad).count()
        asignaturas = Asignatura.objects.filter(
            ano__carrera__universidad=universidad
        ).count()
        recursos = Recurso.objects.filter(
            titulo__startswith=DEMO_PREFIX,
            asignatura__ano__carrera__universidad=universidad,
        ).count()
        self.stdout.write(
            self.style.SUCCESS(
                f'Resumen: 1 universidad, {carreras} carreras, {anos} años, '
                f'{asignaturas} asignaturas, {recursos} recursos.'
            )
        )

    def _clear_demo_data(self):
        universidad = Universidad.objects.filter(nombre=UNIVERSIDAD_NOMBRE).first()
        if universidad is None:
            self.stdout.write('No hay datos de demo para borrar.')
            return

        recursos_qs = Recurso.objects.filter(
            titulo__startswith=DEMO_PREFIX,
            asignatura__ano__carrera__universidad=universidad,
        )
        recursos_borrados = recursos_qs.count()
        recursos_qs.delete()

        asignaturas_borradas = 0
        for codigo, por_ano in ASIGNATURAS.items():
            carrera = Carrera.objects.filter(
                universidad=universidad,
                codigo=codigo,
            ).first()
            if carrera is None:
                continue
            for numero, nombres in por_ano.items():
                for nombre in nombres:
                    asignatura = Asignatura.objects.filter(
                        ano__carrera=carrera,
                        ano__numero=numero,
                        nombre=nombre,
                    ).first()
                    if asignatura is not None and not asignatura.recursos.exists():
                        asignatura.delete()
                        asignaturas_borradas += 1

        anos_borrados = 0
        for nombre, codigo in CARRERAS:
            carrera = Carrera.objects.filter(
                universidad=universidad,
                nombre=nombre,
            ).first()
            if carrera is None:
                continue
            for numero in range(1, 6):
                ano = AnoAcademico.objects.filter(
                    carrera=carrera,
                    numero=numero,
                ).first()
                if ano is not None and not ano.asignaturas.exists():
                    ano.delete()
                    anos_borrados += 1

        carreras_borradas = 0
        for nombre, codigo in CARRERAS:
            carrera = Carrera.objects.filter(
                universidad=universidad,
                nombre=nombre,
            ).first()
            if carrera is not None and not carrera.anos.exists():
                carrera.delete()
                carreras_borradas += 1

        universidad_borrada = 0
        if not universidad.carreras.exists():
            universidad.delete()
            universidad_borrada = 1

        self.stdout.write(
            self.style.WARNING(
                f'Datos de demo eliminados: {recursos_borrados} recursos, '
                f'{asignaturas_borradas} asignaturas, {anos_borrados} años, '
                f'{carreras_borradas} carreras, '
                f'{universidad_borrada} universidad(es).'
            )
        )
