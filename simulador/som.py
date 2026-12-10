"""Som dos alertas na janela: o buzzer da tag e da empilhadeira (tarefa extra da 6.4).

A tela mostra o alerta (3.6); aqui ele também toca. Quem decide tocar é o estado que o nível 3
já guarda em cada agente (agente.sinal e agente.sos), então o som só observa, como a tela.

    colisão        dois bipes agudos, repetidos a cada 1 s enquanto o alerta está ligado
    invasão        um bipe médio, quando liga
    SOS            três bipes curtos, quando o botão é apertado
    outros         um bipe grave, quando liga (tempo NR-33, lotação, sem sinal, bateria baixa)

Os sons são gerados aqui mesmo (ondas senoidais), sem arquivos. Sem placa de som, ou no modo
--gravar, nada toca e nada quebra.

Uso pelo simulador_2d.py:
    som = Som.com_pygame()          # ou Som() para ficar mudo
    som.atualizar(sim.mundo, sim.t) # a cada quadro, depois dos passos
    som.mudo = not som.mudo         # tecla M
"""
import array
import math

# cada som: lista de (frequência em Hz, duração em s); frequência 0 = silêncio
TONS = {
    "colisao": [(1000, 0.12), (0, 0.06), (1000, 0.12)],
    "invasao": [(660, 0.30)],
    "sos": [(880, 0.08), (0, 0.06), (880, 0.08), (0, 0.06), (880, 0.08)],
    "padrao": [(520, 0.22)],
}
REPETE_S = {"colisao": 1.0}      # motivos que repetem enquanto o alerta está ligado


def onda(partes, taxa=22050, canais=1, volume=0.35):
    """Amostras de 16 bits com sinal, já intercaladas se houver mais de um canal. Cada trecho
    começa e termina suave (5 ms), para não estalar."""
    amostras = array.array("h")
    rampa = max(1, int(0.005 * taxa))
    for freq, dur in partes:
        n = int(dur * taxa)
        for i in range(n):
            if freq == 0:
                v = 0
            else:
                env = min(1.0, i / rampa, (n - 1 - i) / rampa)
                v = int(32767 * volume * env * math.sin(2 * math.pi * freq * i / taxa))
            amostras.extend([v] * canais)
    return amostras.tobytes()


class Som:
    def __init__(self, tocar=None):
        """tocar(nome): toca o som TONS[nome]; sem ela, o Som fica mudo de vez."""
        self._tocar = tocar
        self.mudo = False
        self._sinal = {}         # id -> motivo que estava tocando
        self._quando = {}        # id -> hora da simulação do último toque desse agente
        self._sos = {}           # id -> SOS estava apertado

    @classmethod
    def com_pygame(cls):
        """Som pelo pygame.mixer, no formato em que o mixer já estiver aberto. Sem áudio: mudo."""
        try:
            import pygame
            if not pygame.mixer.get_init():
                pygame.mixer.init(22050, -16, 1)
            taxa, _, canais = pygame.mixer.get_init()
            sons = {nome: pygame.mixer.Sound(buffer=onda(partes, taxa, canais)) for nome, partes in TONS.items()}
        except Exception:            # sem placa de som, driver "dummy" etc.
            return cls()
        return cls(lambda nome: sons[nome].play())

    def atualizar(self, mundo, t):
        """Toca o que mudou desde a última chamada. Cada som toca no máximo uma vez por chamada,
        mesmo que a empilhadeira e o pedestre recebam o mesmo alerta juntos."""
        tocar = set()
        for a in mundo:
            motivo, sos = getattr(a, "sinal", None), getattr(a, "sos", False)
            som = motivo if motivo in TONS else "padrao"
            if motivo and motivo != self._sinal.get(a.id):
                tocar.add(som)
                self._quando[a.id] = t
            elif motivo in REPETE_S and t - self._quando.get(a.id, t) >= REPETE_S[motivo] - 1e-9:
                tocar.add(som)
                self._quando[a.id] = t
            if sos and not self._sos.get(a.id):
                tocar.add("sos")
            self._sinal[a.id], self._sos[a.id] = motivo, sos
        if self._tocar and not self.mudo:
            for nome in sorted(tocar):
                self._tocar(nome)
        return tocar
