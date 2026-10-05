"""
Genera el manual del portal de proveedores en PDF, bilingue EN / 中文.

    python manual/generar_manual.py

Las capturas salen de manual/capturas, tomadas del portal corriendo de
verdad: cada pantalla del manual es la pantalla que el proveedor va a ver.

El chino necesita una fuente CJK. ReportLab trae STSong-Light embebida como
CID font, asi que no hace falta instalar nada en la maquina.
"""
import os
import re

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    Image,
    KeepTogether,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

AQUI = os.path.dirname(os.path.abspath(__file__))
CAPTURAS = os.path.join(AQUI, "capturas")
SALIDA = os.path.join(AQUI, "Daytona-Supplier-Portal-Guide.pdf")

PORTAL = "https://proveedores-jcev.vercel.app"
CORREO = "importaciones@daytona.com.ec"

# La paleta del portal, para que el manual y la pantalla se vean de la misma
# familia.
TINTA = colors.HexColor("#15171b")
TINTA_2 = colors.HexColor("#565b63")
TINTA_3 = colors.HexColor("#757a83")
ROJO = colors.HexColor("#c2352b")
LINEA = colors.HexColor("#e3e0d9")
FONDO_CAB = colors.HexColor("#eeebe4")
AMBAR_BG = colors.HexColor("#fbf2dc")
AMBAR_LINEA = colors.HexColor("#c9a94a")

pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
CN = "STSong-Light"
EN = "Helvetica"
EN_BOLD = "Helvetica-Bold"

ANCHO_UTIL = A4[0] - 40 * mm

# Helvetica no tiene glifos chinos: un caracter CJK en un parrafo Helvetica
# sale como un cuadro negro. Esta regex encuentra los tramos CJK (ideogramas,
# puntuacion ideografica y formas de ancho completo) para envolverlos en la
# fuente china. Asi se puede escribir "Sign out 退出" en una sola linea sin
# tener que partir la frase en dos parrafos.
CJK = re.compile(r"[⺀-〿㐀-䶿一-鿿豈-﫿＀-￯]+")


def mixto(texto):
    """Envuelve cada tramo chino en la fuente CJK. Deja el resto intacto."""
    return CJK.sub(lambda m: f"<font name='{CN}'>{m.group(0)}</font>", texto)


def P(texto, estilo_):
    """Parrafo que siempre sabe dibujar el chino que lleve adentro."""
    return Paragraph(mixto(texto), estilo_)


def estilo(nombre, **kw):
    base = dict(fontName=EN, fontSize=10, leading=15, textColor=TINTA_2)
    base.update(kw)
    return ParagraphStyle(nombre, **base)


E = {
    "titulo": estilo("titulo", fontName=EN_BOLD, fontSize=27, leading=32, textColor=TINTA),
    "titulo_cn": estilo("titulo_cn", fontName=CN, fontSize=19, leading=26, textColor=TINTA),
    "subtitulo": estilo("subtitulo", fontSize=11.5, leading=17, textColor=TINTA_3),
    "kicker": estilo("kicker", fontName=EN_BOLD, fontSize=8, leading=11, textColor=ROJO),
    "paso": estilo("paso", fontName=EN_BOLD, fontSize=15, leading=20, textColor=TINTA),
    "paso_cn": estilo("paso_cn", fontName=CN, fontSize=13, leading=19, textColor=TINTA),
    "en": estilo("en", fontSize=9.8, leading=14.5),
    "cn": estilo("cn", fontName=CN, fontSize=9.8, leading=16, textColor=TINTA_2),
    "nota_en": estilo("nota_en", fontSize=9, leading=13.5, textColor=TINTA_2),
    "nota_cn": estilo("nota_cn", fontName=CN, fontSize=9, leading=15, textColor=TINTA_2),
    "celda_en": estilo("celda_en", fontSize=8.8, leading=12.5, textColor=TINTA),
    "celda_cn": estilo("celda_cn", fontName=CN, fontSize=8.8, leading=13.5, textColor=TINTA_2),
    "pie_img": estilo("pie_img", fontSize=8, leading=11, textColor=TINTA_3, alignment=TA_CENTER),
}


def imagen(archivo, ancho=ANCHO_UTIL):
    """Escala la captura al ancho util conservando la proporcion."""
    from PIL import Image as PILImage

    ruta = os.path.join(CAPTURAS, archivo)
    with PILImage.open(ruta) as im:
        w, h = im.size
    return Image(ruta, width=ancho, height=ancho * h / w)


def paso(numero, titulo_en, titulo_cn, lineas, captura=None, ancho_captura=None):
    """Un paso del manual: titulo bilingue, las instrucciones y la captura.

    `lineas` es una lista de pares (ingles, chino). Van en parrafos separados
    a proposito: una sola linea mezclada obligaria a cambiar de fuente a mitad
    de frase y el resultado se ve sucio.
    """
    partes = [
        P(f"STEP {numero}　步骤 {numero}", E["kicker"]),
        Spacer(1, 3),
        P(titulo_en, E["paso"]),
        P(titulo_cn, E["paso_cn"]),
        Spacer(1, 7),
    ]
    for en, cn in lineas:
        partes.append(P(en, E["en"]))
        partes.append(P(cn, E["cn"]))
        partes.append(Spacer(1, 7))

    if captura:
        partes.append(Spacer(1, 4))
        partes.append(imagen(captura, ancho_captura or ANCHO_UTIL))
    return partes


def aviso(en, cn):
    """Recuadro ambar, el mismo que usa el portal para lo importante."""
    tabla = Table(
        [[P(en, E["nota_en"])], [P(cn, E["nota_cn"])]],
        colWidths=[ANCHO_UTIL],
    )
    tabla.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), AMBAR_BG),
                ("LINEBEFORE", (0, 0), (0, -1), 2, AMBAR_LINEA),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, 0), 9),
                ("BOTTOMPADDING", (0, 0), (-1, 0), 1),
                ("TOPPADDING", (0, 1), (-1, 1), 1),
                ("BOTTOMPADDING", (0, 1), (-1, 1), 9),
            ]
        )
    )
    return tabla


def tabla_columnas():
    """Las seis columnas que llena el proveedor."""
    filas = [
        (
            "Column　列",
            "What to enter　填写内容",
        ),
        (
            "1. Qty<br/><font name='STSong-Light'>数量</font>",
            "How many units of this model are in this order.<br/>"
            "<font name='STSong-Light'>该订单中此车型的数量。</font>",
        ),
        (
            "2. Paid?<br/><font name='STSong-Light'>是否到账</font>",
            "YES if you already received our payment, NO if not.<br/>"
            "<font name='STSong-Light'>已收到我司付款选 YES，未收到选 NO。</font>",
        ),
        (
            "3. Paid date<br/><font name='STSong-Light'>到账日期</font>",
            "The date the payment arrived. Disabled when you answer NO.<br/>"
            "<font name='STSong-Light'>款项到账日期。选 NO 时该栏不可填。</font>",
        ),
        (
            "4. Ready date<br/><font name='STSong-Light'>预计备货完成</font>",
            "<b>The date we need most.</b> When the goods will be ready to ship.<br/>"
            "<font name='STSong-Light'><b>我司最需要的日期。</b>货物预计可发运的日期。</font>",
        ),
        (
            "5. Status<br/><font name='STSong-Light'>订单状态</font>",
            "NOT STARTED · IN PRODUCTION · READY · SHIPPED · ON HOLD · CANCELLED<br/>"
            "<font name='STSong-Light'>请从列表中选择当前状态。</font>",
        ),
        (
            "6. Remarks<br/><font name='STSong-Light'>备注</font>",
            "Anything we should know: delays, partial shipments, changes.<br/>"
            "<font name='STSong-Light'>需要我司了解的情况：延误、分批发运、变更等。</font>",
        ),
    ]
    datos = [
        [
            P(a, E["celda_en"] if i else ParagraphStyle("cab", parent=E["celda_en"], fontName=EN_BOLD)),
            P(b, E["celda_en"] if i else ParagraphStyle("cab2", parent=E["celda_en"], fontName=EN_BOLD)),
        ]
        for i, (a, b) in enumerate(filas)
    ]
    tabla = Table(datos, colWidths=[42 * mm, ANCHO_UTIL - 42 * mm], repeatRows=1)
    tabla.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), FONDO_CAB),
                ("GRID", (0, 0), (-1, -1), 0.5, LINEA),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    return tabla


def pie(canvas, doc):
    canvas.saveState()
    canvas.setFont(EN, 7.5)
    canvas.setFillColor(TINTA_3)
    canvas.drawString(20 * mm, 12 * mm, "Daytona Motocicletas · Supplier Portal")
    canvas.drawRightString(A4[0] - 20 * mm, 12 * mm, str(canvas.getPageNumber()))
    canvas.setStrokeColor(LINEA)
    canvas.setLineWidth(0.5)
    canvas.line(20 * mm, 16 * mm, A4[0] - 20 * mm, 16 * mm)
    canvas.restoreState()


def portada():
    return [
        Spacer(1, 40 * mm),
        P("DAYTONA MOTOCICLETAS", E["kicker"]),
        Spacer(1, 10),
        P("Supplier Portal", E["titulo"]),
        P("供应商门户　使用手册", E["titulo_cn"]),
        Spacer(1, 6),
        P("User guide for monthly order status reporting", E["subtitulo"]),
        P(
            "<font name='STSong-Light'>月度订单状态填报使用说明</font>", E["subtitulo"]
        ),
        Spacer(1, 22),
        aviso(
            f"Sign in at <b>{PORTAL}</b> with the supplier name exactly as it "
            f"appears on our purchase orders. Questions: {CORREO}",
            f"请访问 <b>{PORTAL}</b> 登录，供应商名称须与我司订单上完全一致。"
            f"如有疑问请联系：{CORREO}",
        ),
        PageBreak(),
    ]


def construir():
    doc = BaseDocTemplate(
        SALIDA,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=22 * mm,
        title="Daytona Motocicletas - Supplier Portal Guide",
        author="Daytona Motocicletas",
        subject="Supplier Portal user guide / 供应商门户使用手册",
    )
    marco = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="cuerpo")
    doc.addPageTemplates([PageTemplate(id="normal", frames=[marco], onPage=pie)])

    historia = portada()

    historia += paso(
        1,
        "Sign in",
        "登录",
        [
            (
                f"Open <b>{PORTAL}</b>. Type your supplier name exactly as it appears "
                "on our purchase orders, and your password.",
                f"打开 <b>{PORTAL}</b>。输入与我司订单上完全一致的供应商名称，以及密码。",
            ),
            (
                "<b>The first time, your password is your own company name.</b>",
                "<b>首次登录时，密码即贵司名称。</b>",
            ),
        ],
        "02-login-lleno.jpg",
    )
    historia.append(PageBreak())

    historia += paso(
        2,
        "First time: choose your own password",
        "首次登录：设置新密码",
        [
            (
                "Before you can see your orders, the portal asks you to replace the "
                "password we gave you. This happens only once.",
                "在查看订单之前，门户会要求贵司替换我司提供的初始密码。此步骤仅需一次。",
            ),
            (
                "<b>Current password</b> is your company name. The new one needs at "
                "least 6 characters and cannot be your company name again.",
                "<b>当前密码</b>为贵司名称。新密码至少 6 位，且不能与贵司名称相同。",
            ),
        ],
        "03-clave-obligatoria.jpg",
    )
    historia.append(Spacer(1, 10))
    historia.append(
        aviso(
            "Keep your new password safe. The portal cannot recover it for you — "
            f"if you lose it, write to {CORREO} and we will reset it.",
            f"请妥善保管新密码。门户无法自行找回密码，如遗失请联系 {CORREO}，我司将为贵司重置。",
        )
    )
    historia.append(PageBreak())

    historia += paso(
        3,
        "Your orders",
        "贵司的订单",
        [
            (
                "You see only your own orders, the ones currently in production. "
                "The grey columns are filled by Daytona and cannot be edited.",
                "贵司仅能看到自己目前在产的订单。灰色栏位由 Daytona 填写，不可编辑。",
            ),
            (
                "The counters at the top show how many lines are done and how many "
                "are still pending.",
                "顶部的计数显示已填写和待填写的行数。",
            ),
        ],
        "05-ordenes-vacio.jpg",
    )
    historia.append(Spacer(1, 8))
    historia.append(imagen("z2-contadores.jpg"))
    historia.append(Spacer(1, 3))
    historia.append(
        P(
            "Total lines · Completed · Pending　总行数 · 已填写 · 待填写", E["pie_img"]
        )
    )
    historia.append(PageBreak())

    historia += paso(
        4,
        "What to fill in",
        "需要填写的内容",
        [
            (
                "Six columns. A line counts as complete when Qty, Paid? and "
                "Ready date are filled in.",
                "共六栏。填写数量、是否到账和预计备货完成日期后，该行即视为完成。",
            )
        ],
    )
    historia.append(Spacer(1, 4))
    historia.append(tabla_columnas())
    historia.append(Spacer(1, 10))
    historia.append(imagen("z3-columnas.jpg"))
    historia.append(PageBreak())

    historia += paso(
        5,
        "Save your work",
        "保存填写内容",
        [
            (
                "Write your name in <b>Completed by</b> so we know who filled the "
                "report. Then press the red button at the bottom right.",
                "请在 <b>填表人</b> 栏填写姓名，以便我司知悉填报人。然后点击右下角的红色按钮。",
            ),
            (
                "The button tells you how many lines are waiting to be saved. Lines "
                "already saved show a green check and the time they were saved.",
                "按钮会显示待保存的行数。已保存的行会显示绿色对勾及保存时间。",
            ),
        ],
        "08-guardado-arriba.jpg",
    )
    historia.append(Spacer(1, 8))
    historia.append(imagen("z4-guardar.jpg", 95 * mm))
    historia.append(Spacer(1, 10))
    historia.append(
        aviso(
            "Nothing is sent to Daytona until you press Save. If you close the page "
            "with unsaved changes, your browser will warn you first.",
            "点击保存前，内容不会提交给 Daytona。若在未保存的情况下关闭页面，浏览器会先行提示。",
        )
    )
    historia.append(PageBreak())

    historia += paso(
        6,
        "Filter by status",
        "按状态筛选",
        [
            (
                "Use <b>Filter by status</b> to show only the lines in one status — "
                "for example only the ones you have not answered yet.",
                "使用 <b>按状态筛选</b> 只显示某一状态的行，例如仅显示尚未填写的行。",
            ),
            (
                "The filter only changes what you see. The counters keep counting all "
                "your lines, and a line you edited stays ready to save even if the "
                "filter hides it.",
                "筛选只影响显示内容。计数仍统计全部行；已编辑但被筛选隐藏的行，仍会一并保存。",
            ),
        ],
        "09-filtro.jpg",
    )
    historia.append(PageBreak())

    historia += paso(
        7,
        "Change your password later",
        "之后修改密码",
        [
            (
                "Press <b>Password　密码</b> at the top of the orders screen whenever "
                "you want to change it again.",
                "如需再次修改密码，请点击订单页面顶部的 <b>Password　密码</b>。",
            )
        ],
    )
    historia.append(Spacer(1, 4))
    historia.append(imagen("z1-encabezado.jpg", 110 * mm))
    historia.append(Spacer(1, 10))
    historia.append(imagen("10-clave-voluntaria.jpg"))
    historia.append(PageBreak())

    historia += paso(
        8,
        "Sign out",
        "退出登录",
        [
            (
                "Press <b>Sign out　退出</b> when you finish, especially on a shared "
                "computer. Save first — signing out does not save.",
                "填报完成后请点击 <b>Sign out　退出</b>，在共用电脑上尤其重要。退出前请先保存，退出本身不会保存内容。",
            )
        ],
        "01-login.jpg",
    )
    historia.append(Spacer(1, 12))
    historia.append(
        KeepTogether(
            [
                P("Need help?", E["paso"]),
                P("需要帮助？", E["paso_cn"]),
                Spacer(1, 6),
                P(
                    f"Write to <b>{CORREO}</b> if you cannot sign in, if you lost your "
                    "password, or if an order is missing from your list.",
                    E["en"],
                ),
                P(
                    f"如无法登录、密码遗失，或列表中缺少某笔订单，请联系 <b>{CORREO}</b>。",
                    E["cn"],
                ),
            ]
        )
    )

    doc.build(historia)
    print(f"PDF generado: {SALIDA}")
    print(f"paginas: ver el archivo ({os.path.getsize(SALIDA) / 1024:.0f} KB)")


if __name__ == "__main__":
    construir()
