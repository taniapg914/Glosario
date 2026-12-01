"""
Supermercado inteligente (modulo independiente del hotel).

Que hace:
  1. Caja: eliges un producto, se anota en el ticket, se suma el total y se calcula el cambio.
  2. Ruta: BFS busca la ruta mas corta desde la Entrada hasta la seccion del producto.
  3. Inventario: cada producto puede estar disponible, apartado o agotado.
  4. Voz: el navegador avisa con voz cada accion importante.

Como usarlo en app.py:
    from supermercado import supermercado_bp
    app.register_blueprint(supermercado_bp)

Y guarda supermercado.html dentro de la carpeta templates/.
"""

from collections import Counter, deque

from flask import Blueprint, render_template, request

supermercado_bp = Blueprint("supermercado", __name__)

# ----------------------------------------------------------------------
# DATOS (en memoria, igual que las reservas del hotel)
# ----------------------------------------------------------------------

# Mapa del supermercado como grafo: lugar -> lugares conectados
MAPA_SUPER = {
    "Entrada": ["Pasillo 1", "Pasillo 2"],
    "Pasillo 1": ["Frutas y verduras", "Panadería"],
    "Pasillo 2": ["Lácteos", "Bebidas"],
    "Frutas y verduras": [],
    "Panadería": [],
    "Lácteos": [],
    "Bebidas": [],
}

# Catalogo de productos
PRODUCTOS = {
    "Manzana": {"emoji": "🍎", "precio": 8.00, "ubicacion": "Frutas y verduras"},
    "Plátano": {"emoji": "🍌", "precio": 5.00, "ubicacion": "Frutas y verduras"},
    "Pan": {"emoji": "🍞", "precio": 12.00, "ubicacion": "Panadería"},
    "Leche": {"emoji": "🥛", "precio": 24.00, "ubicacion": "Lácteos"},
    "Refresco": {"emoji": "🥤", "precio": 18.00, "ubicacion": "Bebidas"},
    "Jugo": {"emoji": "🧃", "precio": 22.00, "ubicacion": "Bebidas"},
}

STOCK_INICIAL = 5
STOCK = {nombre: STOCK_INICIAL for nombre in PRODUCTOS}
STOCK["Jugo"] = 0  # arranca agotado para poder probar ese estado

APARTADOS = set()  # productos apartados
TICKET = []        # nombres de productos en el ticket actual
ALGORITMO = "bfs"   # 'bfs' o 'dfs'


# ----------------------------------------------------------------------
# FUNCIONES AUXILIARES
# ----------------------------------------------------------------------

def estado_producto(nombre):
    """Devuelve 'agotado', 'apartado' o 'disponible'."""
    if STOCK[nombre] <= 0:
        return "agotado"
    if nombre in APARTADOS:
        return "apartado"
    return "disponible"


def buscar_bfs(mapa, inicio, destino):
    """
    Busqueda en amplitud (BFS).
    Devuelve (pasos, ruta):
      - pasos: lista de eventos para animar ('visita', 'espera', 'exito')
      - ruta: camino mas corto desde inicio hasta destino ([] si no existe)
    """
    cola = deque([inicio])
    visitados = {inicio}
    padre = {inicio: None}
    pasos = []

    while cola:
        actual = cola.popleft()
        pasos.append({"tipo": "visita", "lugar": actual,
                      "texto": f"Revisando: {actual}"})

        if actual == destino:
            pasos.append({"tipo": "exito", "lugar": actual,
                          "texto": f"¡Encontré {destino}!"})
            ruta = []
            nodo = actual
            while nodo is not None:
                ruta.append(nodo)
                nodo = padre[nodo]
            ruta.reverse()
            return pasos, ruta

        for vecino in mapa.get(actual, []):
            if vecino not in visitados:
                visitados.add(vecino)
                padre[vecino] = actual
                cola.append(vecino)
                pasos.append({"tipo": "espera", "lugar": vecino,
                              "texto": f"En la lista de espera: {vecino}"})

    return pasos, []
def buscar_dfs(mapa, inicio, destino):
    """Busqueda en profundidad: baja por una rama completa antes de pasar a la siguiente."""
    pila = [(inicio, None)]   # (lugar, de donde vino)
    visitados = set()
    padre = {}
    pasos = []

    while pila:
        actual, origen = pila.pop()
        if actual in visitados:
            continue
        visitados.add(actual)
        padre[actual] = origen
        pasos.append({"tipo": "visita", "lugar": actual,
                      "texto": f"Revisando: {actual}"})

        if actual == destino:
            pasos.append({"tipo": "exito", "lugar": actual,
                          "texto": f"¡Encontré {destino}!"})
            ruta = []
            nodo = actual
            while nodo is not None:
                ruta.append(nodo)
                nodo = padre[nodo]
            ruta.reverse()
            return pasos, ruta

        # reversed() para que se explore primero el primer vecino de la lista
        for vecino in reversed(mapa.get(actual, [])):
            if vecino not in visitados:
                pila.append((vecino, actual))
                pasos.append({"tipo": "espera", "lugar": vecino,
                              "texto": f"En la pila: {vecino}"})

    return pasos, []


def calcular_niveles(mapa, inicio):
    """Agrupa los lugares por distancia desde la entrada (para dibujar el mapa)."""
    niveles = []
    visitados = {inicio}
    actuales = [inicio]
    while actuales:
        niveles.append(actuales)
        siguientes = []
        for lugar in actuales:
            for vecino in mapa.get(lugar, []):
                if vecino not in visitados:
                    visitados.add(vecino)
                    siguientes.append(vecino)
        actuales = siguientes
    return niveles


def total_ticket():
    return round(sum(PRODUCTOS[n]["precio"] for n in TICKET), 2)


def lineas_ticket():
    """Agrupa el ticket: [{nombre, emoji, cantidad, precio, subtotal}]"""
    conteo = Counter(TICKET)
    lineas = []
    for nombre in dict.fromkeys(TICKET):  # conserva el orden de aparicion
        cantidad = conteo[nombre]
        precio = PRODUCTOS[nombre]["precio"]
        lineas.append({
            "nombre": nombre,
            "emoji": PRODUCTOS[nombre]["emoji"],
            "cantidad": cantidad,
            "precio": precio,
            "subtotal": round(precio * cantidad, 2),
        })
    return lineas


def catalogo():
    return [
        {
            "nombre": nombre,
            "emoji": datos["emoji"],
            "precio": datos["precio"],
            "ubicacion": datos["ubicacion"],
            "stock": STOCK[nombre],
            "estado": estado_producto(nombre),
        }
        for nombre, datos in PRODUCTOS.items()
    ]


# ----------------------------------------------------------------------
# RUTA PRINCIPAL
# ----------------------------------------------------------------------

@supermercado_bp.route("/Supermercado", methods=["GET", "POST"])
def supermercado():
    global ALGORITMO
    mensaje = None
    voz = None
    cambio = None
    seleccionado = None
    animar = False
    

    if request.method == "POST":
        accion = request.form.get("accion", "")
        producto = request.form.get("producto", "")
        if producto not in PRODUCTOS:
            producto = None

        # --- Acciones sobre un producto ---
        if producto:
            seleccionado = producto
            estado = estado_producto(producto)

            if accion == "buscar":
                animar = True
                mensaje = f"Producto reconocido: {producto}."
                voz = f"{producto}. Voy a buscar la ruta."

            elif accion == "agregar":
                if estado == "disponible":
                    STOCK[producto] -= 1
                    TICKET.append(producto)
                    mensaje = f"{producto} agregado al ticket."
                    voz = f"{producto} agregado. Total, {total_ticket():.2f} pesos."
                elif estado == "apartado":
                    mensaje = f"⚠️ {producto} está apartado y no se puede vender."
                    voz = f"{producto} está apartado."
                else:
                    mensaje = f"⚠️ {producto} está agotado."
                    voz = f"{producto} está agotado."

            elif accion == "apartar":
                if estado == "disponible":
                    APARTADOS.add(producto)
                    mensaje = f"✅ {producto} apartado."
                    voz = f"{producto} apartado."
                elif estado == "apartado":
                    mensaje = f"⚠️ {producto} ya está apartado."
                    voz = f"{producto} ya estaba apartado."
                else:
                    mensaje = f"⚠️ {producto} está agotado, no se puede apartar."
                    voz = f"{producto} está agotado."

            elif accion == "liberar":
                if producto in APARTADOS:
                    APARTADOS.discard(producto)
                    mensaje = f"🔓 {producto} ahora está disponible."
                    voz = f"{producto} disponible."

            elif accion == "reponer":
                STOCK[producto] = STOCK_INICIAL
                mensaje = f"📦 {producto} repuesto ({STOCK_INICIAL} piezas)."
                voz = f"{producto} repuesto."

        # --- Acciones sobre el ticket ---
                # --- Acciones sobre el ticket y el algoritmo ---
        if accion == "vaciar":
            for nombre in TICKET:      # el producto vuelve al inventario
                STOCK[nombre] += 1
            TICKET.clear()
            mensaje = "Ticket vacío."
            voz = "Ticket vacío."

        elif accion == "cobrar":
            total = total_ticket()
            try:
                pago = float(request.form.get("pago", "") or 0)
            except ValueError:
                pago = 0.0

            if not TICKET:
                mensaje = "⚠️ El ticket está vacío."
                voz = "El ticket está vacío."
            elif pago < total:
                falta = round(total - pago, 2)
                mensaje = f"⚠️ Pago insuficiente. Faltan ${falta:.2f}."
                voz = f"Pago insuficiente. Faltan {falta:.2f} pesos."
            else:
                cambio = round(pago - total, 2)
                mensaje = f"✅ Venta completada. Total ${total:.2f}. Cambio ${cambio:.2f}."
                voz = f"Gracias por su compra. Su cambio es de {cambio:.2f} pesos."
                TICKET.clear()  # las piezas ya se descontaron del inventario

        elif accion == "algoritmo":
            ALGORITMO = "dfs" if request.form.get("tipo") == "dfs" else "bfs"
            nombre = "profundidad (DFS)" if ALGORITMO == "dfs" else "amplitud (BFS)"
            mensaje = f"Algoritmo cambiado a búsqueda en {nombre}."
            voz = f"Búsqueda en {'profundidad' if ALGORITMO == 'dfs' else 'amplitud'}."

    # Ruta BFS hacia el producto seleccionado
       # Ruta hacia el producto seleccionado (BFS o DFS)
    pasos, ruta = [], []
    if seleccionado:
        destino = PRODUCTOS[seleccionado]["ubicacion"]
        buscar = buscar_dfs if ALGORITMO == "dfs" else buscar_bfs
        pasos, ruta = buscar(MAPA_SUPER, "Entrada", destino)

    datos_seleccionado = None
    if seleccionado:
        datos_seleccionado = {
            "nombre": seleccionado,
            "emoji": PRODUCTOS[seleccionado]["emoji"],
            "precio": PRODUCTOS[seleccionado]["precio"],
            "ubicacion": PRODUCTOS[seleccionado]["ubicacion"],
            "stock": STOCK[seleccionado],
            "estado": estado_producto(seleccionado),
        }

    return render_template(
        "supermercado.html",
        catalogo=catalogo(),
        seleccionado=datos_seleccionado,
        niveles=calcular_niveles(MAPA_SUPER, "Entrada"),
        pasos=pasos,
        ruta=ruta,
        animar=animar,
        mensaje=mensaje,
        voz=voz,
        cambio=cambio,
        algoritmo=ALGORITMO,
        ticket=lineas_ticket(),
        total=total_ticket(),
    )
