# Esqueleto original do sim.py, guardado como referência (tarefa 0.2).
# Um passo = mundo anda -> tag mede -> rádio -> decide -> avisa. Roda sozinho, no terminal:
#     uv run cenarios/esqueleto.py
import math, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import CONFIG, SENSORES, COLISAO

C = {**CONFIG, **SENSORES, **COLISAO, "perda_pacote": 0.05}   # o esqueleto usa a perda fixa antiga

random.seed(C["semente"])

class Agente:
    def __init__(self, id, tipo, x, y, dx, dy, vel):
        self.id, self.tipo = id, tipo
        self.x, self.y = x, y              # posição REAL (só o simulador sabe)
        self.dx, self.dy = dx, dy          # direção do movimento
        self.vel = self.vel_normal = vel   # m/s

    def mover(self, dt):                                   # 1. mundo anda
        self.x += self.dx * self.vel * dt
        self.y += self.dy * self.vel * dt

    def medir(self, t):                                    # 2. tag mede, com erro
        e = C["erro_posicao_m"]
        return {"id": self.id, "tipo": self.tipo, "ts": t,
                "x": self.x + random.gauss(0, e),
                "y": self.y + random.gauss(0, e)}

def radio(msg):                                            # 3. rádio entrega ou perde
    return None if random.random() < C["perda_pacote"] else msg

class Decisor:                                             # 4. decide
    # no projeto real: chip da empilhadeira (colisão, P2P) ou nó de borda (zonas)
    def __init__(self):
        self.hist = {}                     # id -> mensagens da janela

    def receber(self, m):
        h = self.hist.setdefault(m["id"], [])
        h.append(m)
        while m["ts"] - h[0]["ts"] > C["janela_vel_s"]:
            h.pop(0)

    def estado(self, id):                  # última posição + velocidade estimada
        h = self.hist[id]
        a, b = h[0], h[-1]
        dt = b["ts"] - a["ts"]
        if dt < 0.5:
            return b["x"], b["y"], 0.0, 0.0
        return b["x"], b["y"], (b["x"] - a["x"]) / dt, (b["y"] - a["y"]) / dt

    def risco(self, id_a, id_b):           # olha o futuro, um passo por vez
        ax, ay, avx, avy = self.estado(id_a)
        bx, by, bvx, bvy = self.estado(id_b)
        passos = round(C["horizonte_s"] / C["dt"])
        menor = min(math.hypot((ax + avx*s) - (bx + bvx*s),
                               (ay + avy*s) - (by + bvy*s))
                    for s in (k * C["dt"] for k in range(passos + 1)))
        return menor < C["raio_critico_m"]

# cenário do teste 1: cruzamento
emp = Agente("emp-01", "empilhadeira", 2, 10, 1, 0, 2.5)
ped = Agente("ped-01", "pedestre", 18, 2.3, 0, 1, 1.2)
dec, t, alerta, sem_risco, menor_real = Decisor(), 0.0, False, 0, math.inf

while t < 16:
    for ag in (emp, ped):
        ag.mover(C["dt"])
        msg = radio(ag.medir(t))
        if msg:
            dec.receber(msg)
    if "emp-01" in dec.hist and "ped-01" in dec.hist:
        if dec.risco("emp-01", "ped-01"):                  # 5. avisa
            if not alerta:
                print(f"{t:5.1f} s  ALERTA: empilhadeira freia")
            alerta, sem_risco = True, 0
        elif alerta:
            sem_risco += 1                                 # passos seguidos sem risco
            if sem_risco >= round(C["segura_alerta_s"] / C["dt"]):
                print(f"{t:5.1f} s  fim do alerta")
                alerta = False
    if alerta:
        emp.vel = max(0.0, emp.vel - 2.0 * C["dt"])
    else:
        emp.vel = min(emp.vel_normal, emp.vel + 1.0 * C["dt"])
    menor_real = min(menor_real, math.hypot(emp.x - ped.x, emp.y - ped.y))
    t += C["dt"]

print(f"menor distância real: {menor_real:.2f} m")
