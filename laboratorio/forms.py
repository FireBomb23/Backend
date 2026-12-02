"""Formulários do portal web (app `laboratorio`).

PARA A DEFESA
- O mixin `W` aplica a classe CSS `form-control` a todos os campos, para os
  formulários ficarem com o mesmo aspeto sem repetir código.
- Há formulários para clínicas, médicos, pacientes, encomendas, trabalhos,
  grupos de dentes, materiais e upload de ficheiros.
"""

from django import forms
from . import models as m


class W:
    """Mixin: aplica a classe CSS a todos os widgets."""
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        for f in self.fields.values():
            f.widget.attrs.setdefault("class", "form-control")


class DateInput(forms.DateInput):
    input_type = "date"

    def __init__(self, **kw):
        kw.setdefault("format", "%Y-%m-%d")
        super().__init__(**kw)


class ClinicaForm(W, forms.ModelForm):
    class Meta:
        model = m.Clinica
        fields = ["nome", "nif", "morada", "email", "telefone"]


class MedicoForm(W, forms.ModelForm):
    class Meta:
        model = m.Medico
        fields = ["nome", "especialidade", "contato", "clinica"]


class PacienteForm(W, forms.ModelForm):
    class Meta:
        model = m.Paciente
        fields = ["nome", "data_nascimento", "genero", "contato"]
        widgets = {"data_nascimento": DateInput()}


class EncomendaNovaForm(W, forms.Form):
    """Criação -> chama o procedimento sp_criar_encomenda_completa (encomenda + 1.º trabalho)."""
    medico = forms.ModelChoiceField(m.Medico.objects.all())
    paciente = forms.ModelChoiceField(m.Paciente.objects.all())
    data_prevista = forms.DateField(required=False, widget=DateInput())
    observacoes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}))
    informacoes_clinicas = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}))
    tipo_trabalho = forms.ModelChoiceField(m.TipoTrabalho.objects.all(), label="Tipo do 1.º trabalho")
    cor = forms.ModelChoiceField(m.Cor.objects.all(), required=False)
    descricao_trabalho = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}))


class EncomendaEditarForm(W, forms.ModelForm):
    class Meta:
        model = m.Encomenda
        fields = ["data_prevista_entrega", "data_entrega", "estado",
                  "observacoes", "informacoes_clinicas", "medico", "paciente"]
        widgets = {"data_prevista_entrega": DateInput(), "data_entrega": DateInput(),
                   "observacoes": forms.Textarea(attrs={"rows": 3}),
                   "informacoes_clinicas": forms.Textarea(attrs={"rows": 3})}


class CancelarForm(W, forms.Form):
    motivo = forms.CharField(max_length=200)


class TrabalhoNovoForm(W, forms.Form):
    """Criação -> chama o procedimento sp_adicionar_trabalho."""
    tipo_trabalho = forms.ModelChoiceField(m.TipoTrabalho.objects.all())
    cor = forms.ModelChoiceField(m.Cor.objects.all(), required=False)
    material = forms.CharField(required=False, max_length=100)
    descricao = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 3}))


class GrupoDentesForm(W, forms.Form):
    designacao = forms.CharField(max_length=100)
    cor = forms.ModelChoiceField(m.Cor.objects.all(), required=False)
    material = forms.ModelChoiceField(m.Material.objects.all(), required=False)
    observacoes = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}))
    dentes = forms.ModelMultipleChoiceField(
        m.Dente.objects.all(), widget=forms.SelectMultiple(attrs={"size": 10}))


class TrabalhoMaterialForm(W, forms.ModelForm):
    class Meta:
        model = m.TrabalhoMaterial
        fields = ["material", "quantidade", "observacoes"]


class UploadForm(W, forms.Form):
    ficheiro = forms.FileField()
