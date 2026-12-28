"""
Formulários Django (`forms.Form` e `forms.ChoiceField`, sem `ModelForm`) — ABD Aulas 6 e 7.
As opções das dropdowns são carregadas dinamicamente a partir de `lab.basededados`.
"""

from django import forms

from lab import basededados


class ClinicaForm(forms.Form):
    nome = forms.CharField(label="Nome", max_length=150)
    nif = forms.CharField(label="NIF", max_length=20)
    morada = forms.CharField(label="Morada", required=False, max_length=255)
    telefone = forms.CharField(label="Telefone", required=False, max_length=30)
    email = forms.EmailField(label="Email", required=False)


class MedicoForm(forms.Form):
    nome = forms.CharField(label="Nome", max_length=150)
    especialidade = forms.CharField(label="Especialidade", required=False, max_length=120)
    contato = forms.CharField(label="Contacto", required=False, max_length=50)
    id_clinica = forms.ChoiceField(label="Clínica")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["id_clinica"].choices = [
            (str(c["id_clinica"]), f"{c['nome']} (NIF {c['nif']})")
            for c in basededados.listar_clinicas()
        ]


class PacienteForm(forms.Form):
    nome = forms.CharField(label="Nome", max_length=150)
    data_nascimento = forms.DateField(label="Data de Nascimento", required=False, widget=forms.DateInput(attrs={"type": "date"}))
    genero = forms.CharField(label="Género", required=False, max_length=30)
    contato = forms.CharField(label="Contacto", required=False, max_length=50)


class MaterialForm(forms.Form):
    designacao = forms.CharField(label="Designação", max_length=120)
    unidade_medida = forms.CharField(label="Unidade de Medida", required=False, max_length=40)
    lote = forms.CharField(label="Lote", required=False, max_length=60)
    descricao = forms.CharField(label="Descrição", required=False, widget=forms.Textarea(attrs={"rows": 2}))


class EncomendaForm(forms.Form):
    id_medico = forms.ChoiceField(label="Médico")
    id_paciente = forms.ChoiceField(label="Paciente")
    data_prevista_entrega = forms.DateField(label="Data Prevista de Entrega", required=False, widget=forms.DateInput(attrs={"type": "date"}))
    id_tipo_trabalho = forms.ChoiceField(label="Tipo de Trabalho")
    id_cor = forms.ChoiceField(label="Cor", required=False)
    descricao_trabalho = forms.CharField(label="Descrição do Trabalho", required=False, max_length=255)
    observacoes = forms.CharField(label="Observações", required=False, widget=forms.Textarea(attrs={"rows": 2}))
    informacoes_clinicas = forms.CharField(label="Informações Clínicas", required=False, widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["id_medico"].choices = [
            (str(m["id_medico"]), f"{m['nome']} — {m['clinica_nome']}")
            for m in basededados.listar_medicos()
        ]
        self.fields["id_paciente"].choices = [
            (str(p["id_paciente"]), p["nome"])
            for p in basededados.listar_pacientes()
        ]
        self.fields["id_tipo_trabalho"].choices = [
            (str(t["id_tipo_trabalho"]), t["designacao"])
            for t in basededados.listar_tipos_trabalho()
        ]
        self.fields["id_cor"].choices = [("", "---")] + [
            (str(c["id_cor"]), f"{c['codigo']} — {c['designacao']}")
            for c in basededados.listar_cores()
        ]


class UtilizadorForm(forms.Form):
    username = forms.CharField(label="Utilizador", max_length=100)
    email = forms.EmailField(label="Email")
    password = forms.CharField(label="Palavra-passe", widget=forms.PasswordInput)
    first_name = forms.CharField(label="Primeiro Nome", required=False, max_length=100)
    last_name = forms.CharField(label="Último Nome", required=False, max_length=100)
    tipo_utilizador = forms.ChoiceField(
        label="Perfil",
        choices=[("ADMIN", "Administrador"), ("COLABORADOR", "Colaborador"), ("CLIENTE", "Cliente")],
    )
    id_clinica = forms.ChoiceField(label="Clínica (opcional)", required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["id_clinica"].choices = [("", "---")] + [
            (str(c["id_clinica"]), c["nome"])
            for c in basededados.listar_clinicas()
        ]
