import hashlib

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.academic.models import AnoAcademico, Asignatura, Carrera, Universidad
from apps.resources.models import Archivo, Recurso

UNIVERSIDAD_NOMBRE = 'Universidad Central "Marta Abreu" de Las Villas'
UNIVERSIDAD_SIGLAS = 'UCLV'
DEMO_PREFIX = '[Demo] '
DEMO_EMAIL = 'demo@aulacompartida.com'


def _escapar_texto_pdf(texto):
    return (
        texto
        .replace('\\', '\\\\')
        .replace('(', '\\(')
        .replace(')', '\\)')
    )


def _crear_pdf_demo(titulo):
    texto = _escapar_texto_pdf(f'AulaCompartida - {titulo}')
    contenido = f'BT /F1 12 Tf 72 720 Td ({texto}) Tj ET'.encode(
        'latin-1',
        errors='replace',
    )
    objetos = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        (
            b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] '
            b'/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>'
        ),
        (
            b'<< /Length '
            + str(len(contenido)).encode('ascii')
            + b' >>\nstream\n'
            + contenido
            + b'\nendstream'
        ),
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    ]
    salida = bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n')
    offsets = [0]
    for numero, objeto in enumerate(objetos, start=1):
        offsets.append(len(salida))
        salida.extend(f'{numero} 0 obj\n'.encode('ascii'))
        salida.extend(objeto)
        salida.extend(b'\nendobj\n')
    inicio_xref = len(salida)
    salida.extend(f'xref\n0 {len(objetos) + 1}\n'.encode('ascii'))
    salida.extend(b'0000000000 65535 f \n')
    for offset in offsets[1:]:
        salida.extend(f'{offset:010d} 00000 n \n'.encode('ascii'))
    salida.extend(
        (
            f'trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\n'
            f'startxref\n{inicio_xref}\n%%EOF\n'
        ).encode('ascii')
    )
    return bytes(salida)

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
    'AGR': {
        1: [
            'Botánica General',
            'Química General',
            'Matemática I',
            'Física I',
        ],
        2: [
            'Bioquímica',
            'Fisiología Vegetal',
            'Genética',
            'Microbiología Agrícola',
        ],
        3: [
            'Edafología',
            'Fitopatología I',
            'Entomología Agrícola',
            'Riego y Drenaje',
        ],
        4: [
            'Producción de Cultivos I',
            'Producción de Cultivos II',
            'Protección Vegetal',
        ],
        5: [
            'Gestión de Empresas Agropecuarias',
            'Extensión Rural',
            'Trabajo de Diploma',
        ],
    },
    'MVZ': {
        1: [
            'Anatomía Veterinaria I',
            'Histología y Embriología',
            'Bioquímica',
            'Física Biológica',
        ],
        2: [
            'Fisiología Veterinaria',
            'Microbiología Veterinaria',
            'Inmunología',
            'Propedéutica y Semiología',
        ],
        3: [
            'Patología Veterinaria',
            'Farmacología',
            'Toxicología',
            'Alimentación de Animales',
        ],
        4: [
            'Epidemiología Veterinaria',
            'Medicina de Rumiantes',
            'Medicina de Pequeños Animales',
            'Mejora Genética',
        ],
        5: [
            'Sistemas de Producción Animal',
            'Comercialización Agropecuaria',
            'Práctica Veterinaria y Zootécnica',
        ],
    },
    'ECO': {
        1: [
            'Matemática Superior',
            'Microeconomía I',
            'Contabilidad General',
            'Historia Económica',
        ],
        2: [
            'Macroeconomía I',
            'Estadística',
            'Finanzas Públicas',
            'Economía Política',
        ],
        3: [
            'Microeconomía II',
            'Macroeconomía II',
            'Economía Internacional',
            'Econometría',
        ],
        4: [
            'Planificación Económica',
            'Economía Cubana',
            'Gestión de Proyectos',
        ],
    },
    'CON': {
        1: [
            'Contabilidad Básica',
            'Matemática Financiera',
            'Economía I',
            'Informática Aplicada',
        ],
        2: ['Contabilidad Intermedia', 'Costos', 'Finanzas I', 'Estadística'],
        3: [
            'Contabilidad Superior',
            'Auditoría',
            'Finanzas II',
            'Análisis Financiero',
        ],
        4: [
            'Contabilidad Gerencial',
            'Tributación',
            'Control Interno',
            'Práctica Contable',
        ],
    },
    'TUR': {
        1: [
            'Introducción al Turismo',
            'Geografía Turística',
            'Historia del Turismo',
            'Inglés I',
        ],
        2: [
            'Gestión de Empresas Turísticas',
            'Patrimonio Cultural',
            'Marketing Turístico',
            'Inglés II',
        ],
        3: [
            'Planificación Turística',
            'Turismo Sostenible',
            'Alojamiento y Restauración',
            'Francés I',
        ],
        4: [
            'Gestión de Destinos',
            'Eventos y Congresos',
            'Calidad Turística',
        ],
    },
    'DER': {
        1: [
            'Derecho Romano',
            'Teoría del Estado',
            'Historia del Derecho',
            'Introducción al Derecho',
        ],
        2: [
            'Derecho Civil I (Personas)',
            'Derecho Penal I',
            'Derecho Constitucional',
            'Derecho Administrativo',
        ],
        3: [
            'Derecho Civil II (Obligaciones)',
            'Derecho Penal II',
            'Derecho Laboral',
            'Derecho Mercantil',
        ],
        4: [
            'Derecho Procesal Civil',
            'Derecho Procesal Penal',
            'Derecho Internacional Público',
            'Filosofía del Derecho',
        ],
        5: [
            'Derecho de Familia',
            'Derecho Agrario',
            'Práctica Jurídica',
        ],
    },
    'PSI': {
        1: [
            'Historia de la Psicología',
            'Psicología General',
            'Biología Humana',
            'Filosofía',
        ],
        2: [
            'Psicología del Desarrollo',
            'Psicología Social',
            'Estadística',
            'Métodos de Investigación',
        ],
        3: [
            'Psicología Cognitiva',
            'Psicopatología',
            'Psicología Educativa',
            'Psicodiagnóstico',
        ],
        4: [
            'Psicología Clínica',
            'Psicología Organizacional',
            'Intervención Psicosocial',
            'Ética Profesional',
        ],
    },
    'SOC': {
        1: [
            'Introducción a la Sociología',
            'Historia de la Sociología',
            'Metodología de la Investigación Social',
            'Estadística Social',
        ],
        2: [
            'Sociología del Trabajo',
            'Sociología de la Familia',
            'Teoría Sociológica Clásica',
            'Sociología Política',
        ],
        3: [
            'Sociología Rural',
            'Sociología Urbana',
            'Movimientos Sociales',
            'Análisis de Datos Cualitativos',
        ],
        4: [
            'Sociología del Desarrollo',
            'Sociología de la Cultura',
            'Taller de Investigación',
        ],
    },
    'COM': {
        1: [
            'Teoría de la Comunicación',
            'Historia de la Comunicación',
            'Lengua Española',
            'Inglés',
        ],
        2: [
            'Comunicación Organizacional',
            'Comunicación Comunitaria',
            'Redacción Periodística',
            'Fotografía',
        ],
        3: [
            'Comunicación Audiovisual',
            'Diseño Gráfico',
            'Comunicación Digital',
            'Relaciones Públicas',
        ],
        4: [
            'Planificación de la Comunicación',
            'Comunicación Política',
            'Ética de la Comunicación',
        ],
    },
    'PER': {
        1: [
            'Introducción al Periodismo',
            'Géneros Periodísticos I',
            'Lengua Española',
            'Historia de Cuba',
        ],
        2: [
            'Géneros Periodísticos II',
            'Periodismo Informativo',
            'Redacción Periodística',
            'Fotoperiodismo',
        ],
        3: [
            'Periodismo Interpretativo',
            'Periodismo de Investigación',
            'Periodismo Digital',
            'Radio y TV',
        ],
        4: [
            'Periodismo Especializado',
            'Gestión de Medios',
            'Ética Periodística',
        ],
    },
    'LEN': {
        1: [
            'Inglés I',
            'Gramática Inglesa I',
            'Fonética',
            'Historia de la Lengua Inglesa',
        ],
        2: [
            'Inglés II',
            'Gramática Inglesa II',
            'Literatura Inglesa I',
            'Traducción I',
        ],
        3: [
            'Inglés III',
            'Literatura Inglesa II',
            'Traducción II',
            'Lingüística Aplicada',
        ],
        4: [
            'Inglés IV',
            'Literatura Norteamericana',
            'Interpretación',
            'Metodología de la Enseñanza',
        ],
    },
    'IND': {
        1: ['Cálculo I', 'Álgebra Lineal', 'Química General', 'Física I'],
        2: ['Cálculo II', 'Física II', 'Estadística', 'Dibujo Técnico'],
        3: [
            'Investigación de Operaciones I',
            'Termodinámica',
            'Mecánica de Materiales',
            'Economía',
        ],
        4: [
            'Investigación de Operaciones II',
            'Gestión de Calidad',
            'Logística',
            'Seguridad Industrial',
        ],
        5: [
            'Gestión de Proyectos',
            'Ergonomía',
            'Simulación',
            'Trabajo de Diploma',
        ],
    },
    'MEC': {
        1: ['Cálculo I', 'Álgebra Lineal', 'Química General', 'Física I'],
        2: [
            'Cálculo II',
            'Física II',
            'Mecánica Racional',
            'Ciencia de los Materiales',
        ],
        3: [
            'Termodinámica',
            'Mecánica de Fluidos',
            'Resistencia de Materiales',
            'Teoría de Máquinas',
        ],
        4: [
            'Diseño de Elementos de Máquinas',
            'Tecnología de Fabricación',
            'Mantenimiento Industrial',
        ],
        5: [
            'Automatización',
            'Gestión de Mantenimiento',
            'Trabajo de Diploma',
        ],
    },
    'IEL': {
        1: ['Cálculo I', 'Álgebra Lineal', 'Química General', 'Física I'],
        2: [
            'Cálculo II',
            'Física II',
            'Circuitos Eléctricos I',
            'Electrónica Básica',
        ],
        3: [
            'Circuitos Eléctricos II',
            'Máquinas Eléctricas I',
            'Sistemas de Potencia',
            'Control Automático',
        ],
        4: [
            'Máquinas Eléctricas II',
            'Protecciones Eléctricas',
            'Instalaciones Eléctricas',
        ],
        5: [
            'Sistemas Eléctricos de Potencia',
            'Gestión de Energía',
            'Trabajo de Diploma',
        ],
    },
    'IBM': {
        1: ['Cálculo I', 'Álgebra Lineal', 'Química General', 'Física I'],
        2: [
            'Cálculo II',
            'Física II',
            'Anatomía y Fisiología Humana',
            'Circuitos Eléctricos',
        ],
        3: [
            'Electrónica',
            'Señales Biomédicas',
            'Instrumentación Biomédica',
            'Biomecánica',
        ],
        4: [
            'Procesamiento de Imágenes Médicas',
            'Equipos Médicos',
            'Telemedicina',
        ],
        5: [
            'Gestión de Tecnología Médica',
            'Normativas',
            'Trabajo de Diploma',
        ],
    },
    'FAR': {
        1: [
            'Química General',
            'Química Orgánica I',
            'Botánica Farmacéutica',
            'Matemática',
        ],
        2: [
            'Química Analítica Cualitativa',
            'Química Inorgánica',
            'Física',
            'Bioquímica',
        ],
        3: [
            'Farmacognosia',
            'Farmacología I',
            'Toxicología',
            'Química Analítica Cuantitativa',
        ],
        4: [
            'Tecnología Farmacéutica',
            'Farmacología II',
            'Bromatología',
            'Asesoría Farmacéutica',
        ],
        5: [
            'Gestión Farmacéutica',
            'Farmacia Clínica',
            'Trabajo de Diploma',
        ],
    },
    'IQU': {
        1: ['Cálculo I', 'Álgebra Lineal', 'Química General', 'Física I'],
        2: [
            'Cálculo II',
            'Física II',
            'Química Orgánica',
            'Química Analítica',
        ],
        3: [
            'Termodinámica Química',
            'Fenómenos de Transporte',
            'Operaciones Unitarias I',
        ],
        4: [
            'Operaciones Unitarias II',
            'Ingeniería de Reactores',
            'Control de Procesos',
        ],
        5: [
            'Diseño de Plantas',
            'Gestión Ambiental',
            'Trabajo de Diploma',
        ],
    },
    'ARQ': {
        1: [
            'Dibujo Arquitectónico',
            'Geometría Descriptiva',
            'Historia de la Arquitectura I',
            'Matemática',
        ],
        2: [
            'Diseño Arquitectónico I',
            'Historia de la Arquitectura II',
            'Materiales de Construcción',
            'Física',
        ],
        3: [
            'Diseño Arquitectónico II',
            'Estructuras I',
            'Urbanismo I',
            'Teoría de la Arquitectura',
        ],
        4: [
            'Diseño Arquitectónico III',
            'Estructuras II',
            'Urbanismo II',
            'Patrimonio',
        ],
        5: [
            'Proyecto de Grado',
            'Gestión de Proyectos',
            'Práctica Profesional',
        ],
    },
    'ICI': {
        1: ['Cálculo I', 'Álgebra Lineal', 'Química General', 'Física I'],
        2: ['Cálculo II', 'Física II', 'Mecánica Racional', 'Topografía'],
        3: [
            'Resistencia de Materiales',
            'Análisis Estructural I',
            'Materiales de Construcción',
            'Hidráulica',
        ],
        4: [
            'Análisis Estructural II',
            'Diseño de Hormigón',
            'Diseño de Acero',
            'Geotecnia',
        ],
        5: [
            'Proyecto de Edificios',
            'Diseño de Estructuras',
            'Gestión de Obras',
            'Trabajo de Diploma',
        ],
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

            usuario = self._obtener_usuario_demo()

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

                if not recurso.archivos.exists():
                    self._crear_archivo_demo(recurso)
                    self.stdout.write(
                        self.style.SUCCESS(
                            f'Creado archivo demo: {recurso.titulo}'
                        )
                    )
                else:
                    self.stdout.write(
                        f'Ya existía archivo demo: {recurso.titulo}'
                    )

            self._print_summary(universidad)

    def _obtener_usuario_demo(self):
        User = get_user_model()
        usuario = (
            User.objects
            .filter(is_superuser=True)
            .order_by('pk')
            .first()
        )
        if usuario is not None:
            return usuario

        usuario, creado = User.objects.get_or_create(
            email=DEMO_EMAIL,
            defaults={
                'username': 'demo',
                'first_name': 'Usuario',
                'last_name': 'Demo',
                'rol': 'usuario',
            },
        )
        if creado:
            usuario.set_unusable_password()
            usuario.save(update_fields=['password'])
            self.stdout.write(
                self.style.SUCCESS(f'Creado usuario demo: {DEMO_EMAIL}')
            )
        else:
            self.stdout.write(f'Ya existía usuario demo: {DEMO_EMAIL}')
        return usuario

    def _crear_archivo_demo(self, recurso):
        contenido = _crear_pdf_demo(recurso.titulo)
        nombre = f'demo-recurso-{recurso.pk}.pdf'
        Archivo.objects.create(
            recurso=recurso,
            archivo=ContentFile(contenido, name=nombre),
            nombre_original=nombre,
            tipo_mime='application/pdf',
            tamano_bytes=len(contenido),
            hash_sha256=hashlib.sha256(contenido).hexdigest(),
            es_vigente=True,
        )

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
