"""Сборка статьи в формате шаблона XI Пермской конференции по ИИ.

Берёт оформление из Шаблона-образца (приложение к информационному письму),
заменяет содержимое текстом статьи и рисунками.
Запуск: python article/build_article.py [путь_к_информационному_письму.docx]
Результат: article/Igonin_USDRUB_article.docx
"""
import re
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / (
    "Downloads/Ясницкий /1_е_Информационное_письмо_ИСКУССТВЕННЫЙ_ИНТЕЛЛЕКТ_В_РЕШЕНИИ_АКТУАЛЬНЫХ.docx")
OUT = ROOT / "article" / "Igonin_USDRUB_article.docx"

# ------------------------------------------------------------------ разметка
# Текст абзаца — строка; **жирный**, __курсив__, [[выделить жёлтым]] (то, что нужно вписать).

def runs(text, size, base_b=False, base_i=False, font_extra=""):
    out = []
    for tok in re.split(r"(\*\*.*?\*\*|__.*?__|\[\[.*?\]\])", text):
        if not tok:
            continue
        b, i, hl = base_b, base_i, False
        if tok.startswith("**"):
            tok, b = tok[2:-2], True
        elif tok.startswith("__"):
            tok, i = tok[2:-2], True
        elif tok.startswith("[["):
            tok, hl = tok[2:-2], True
        rpr = (f'<w:rFonts w:eastAsia="Calibri"/>{font_extra}' + ("<w:b/>" if b else "")
               + ("<w:i/>" if i else "") + (f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>' if size else "")
               + ('<w:highlight w:val="yellow"/>' if hl else ""))
        out.append(f'<w:r><w:rPr>{rpr}</w:rPr><w:t xml:space="preserve">{escape(tok)}</w:t></w:r>')
    return "".join(out)


def p(text, ppr, size=28, b=False, i=False, font_extra=""):
    return f"<w:p><w:pPr>{ppr}</w:pPr>{runs(text, size, b, i, font_extra)}</w:p>"


BODY = '<w:ind w:firstLine="709"/><w:jc w:val="both"/>'
CENTER = '<w:jc w:val="center"/>'
ABSTR = '<w:ind w:left="284" w:right="283"/><w:jc w:val="both"/>'


def body(t):
    return p(t, BODY)


def heading_title(t):
    return p(t, CENTER, b=True)


def author(t):
    return p(t, '<w:keepNext/><w:suppressAutoHyphens/>' + CENTER, b=True, i=True)


def affil(t, after=0):
    sp = f'<w:spacing w:after="{after}"/>' if after else ""
    return p(t, '<w:suppressAutoHyphens/>' + sp + CENTER)


def email(t):
    return p(t, '<w:spacing w:after="120"/><w:ind w:left="284" w:right="284"/>' + CENTER, size=26)


def abstract(t, last=False):
    sp = '<w:spacing w:after="240"/>' if last else ""
    return p(t, sp + ABSTR, size=26)


def caption(t):
    return p(t, '<w:pStyle w:val="a9"/><w:ind w:firstLine="0"/>' + CENTER,
             font_extra='<w:bCs w:val="0"/><w:color w:val="auto"/>')


def bib(t):
    return (f'<w:p><w:pPr><w:pStyle w:val="a4"/><w:widowControl/><w:numPr><w:ilvl w:val="0"/>'
            f'<w:numId w:val="4"/></w:numPr><w:autoSpaceDE/><w:autoSpaceDN/><w:contextualSpacing/>'
            f'</w:pPr>{runs(t, None)}</w:p>')


IMAGES = []


def figure(path, width_in):
    path = Path(path)
    w, h = Image.open(path).size
    cx = int(width_in * 914400)
    cy = int(cx * h / w)
    n = len(IMAGES) + 1
    rid = f"rIdArt{n}"
    IMAGES.append((rid, path, f"art_fig{n}{path.suffix}"))
    return (f'<w:p><w:pPr><w:keepNext/><w:spacing w:before="120"/>{CENTER}</w:pPr><w:r><w:drawing>'
            f'<wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{cx}" cy="{cy}"/>'
            f'<wp:docPr id="{900 + n}" name="Рисунок {n}"/><wp:cNvGraphicFramePr>'
            f'<a:graphicFrameLocks xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" noChangeAspect="1"/>'
            f'</wp:cNvGraphicFramePr><a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            f'<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            f'<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            f'<pic:nvPicPr><pic:cNvPr id="{n}" name="{path.name}"/><pic:cNvPicPr/></pic:nvPicPr>'
            f'<pic:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData>'
            f'</a:graphic></wp:inline></w:drawing></w:r></w:p>')


def table(rows, widths, size=24):
    border = ''.join(f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="000000"/>'
                     for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
    grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in widths)
    trs = []
    for ri, row in enumerate(rows):
        tcs = []
        for w, cell in zip(widths, row):
            tcs.append(f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/><w:vAlign w:val="center"/></w:tcPr>'
                       f'<w:p><w:pPr><w:jc w:val="center"/></w:pPr>{runs(cell, size, base_b=(ri == 0))}</w:p></w:tc>')
        trs.append(f'<w:tr>{"<w:trPr><w:tblHeader/></w:trPr>" if ri == 0 else ""}{"".join(tcs)}</w:tr>')
    return (f'<w:tbl><w:tblPr><w:tblW w:w="{sum(widths)}" w:type="dxa"/><w:jc w:val="center"/>'
            f'<w:tblBorders>{border}</w:tblBorders><w:tblLayout w:type="fixed"/>'
            f'<w:tblCellMar><w:left w:w="57" w:type="dxa"/><w:right w:w="57" w:type="dxa"/></w:tblCellMar>'
            f'</w:tblPr><w:tblGrid>{grid}</w:tblGrid>{"".join(trs)}</w:tbl>')


def table_caption(t):
    return p(t, '<w:keepNext/><w:spacing w:before="120" w:after="60"/><w:jc w:val="right"/>')


def empty():
    return p("", BODY)


# ------------------------------------------------------------------ содержание
FIG = ROOT / "article" / "fig"
FIGS = ROOT / "figures"
NS = "[[__]]"  # ячейка для результата Нейросимулятора

content = [
    p("УДК 004.032.26", '<w:spacing w:after="240"/><w:jc w:val="both"/>'),
    heading_title("НЕЙРОСЕТЕВОЕ МОДЕЛИРОВАНИЕ КУРСА РУБЛЯ К ДОЛЛАРУ США:"),
    heading_title("ФУНДАМЕНТАЛЬНЫЕ И КОСМИЧЕСКИЕ ФАКТОРЫ"),
    empty(),
    author("Игонин Алексей [[Отчество]]"),
    affil("Национальный исследовательский университет"),
    affil("«Высшая школа экономики» в Перми,"),
    affil("614070, Россия, г. Пермь, ул. Студенческая, 38"),
    email("lesha1gonin@gmail.com"),
    abstract(
        "В статье описана нейросетевая модель прогнозирования официального курса доллара США к рублю "
        "на неделю вперед по десяти факторам: цене нефти, ключевой ставке Банка России, индексу МосБиржи, "
        "индексу доллара, ставке ФРС, санкционному режиму, календарным и космическим факторам. Модель "
        "построена на данных 2015–2026 гг. в программе Нейросимулятор 5 и повторена на Python/Keras. "
        "Средняя относительная ошибка на тестовом множестве составила 1,6 % (Нейросимулятор 5) и 2,5 % "
        "(Keras). Методом замораживания "
        "исследованы зависимости курса от факторов. Влияние солнечной и геомагнитной активности на курс, "
        "отмеченное ранее Пермской научной школой искусственного интеллекта, на современных данных не подтвердилось."),
    abstract("**Ключевые слова**: нейронные сети, персептрон, курс рубля, прогнозирование, "
             "метод замораживания, солнечная активность.", last=True),

    body("**Введение. **Курс рубля к доллару США определяет цены импорта, доходы экспортеров и бюджета. "
         "После 2022 г. условия его формирования резко изменились (санкции, ограничения на движение капитала, "
         "высокая ключевая ставка), поэтому модели, построенные на данных прошлого десятилетия, требуют проверки."),
    body("Прогнозирование валютных курсов – классическая и трудная задача. В работе [6] показано, что "
         "структурные экономические модели на коротких горизонтах не превосходят «случайное блуждание», "
         "т.е. прогноз «завтра курс будет таким же, как сегодня». Этот результат подтверждается в современных "
         "обзорах [7, 8], в том числе для методов машинного обучения [9]. Для курса рубля важную роль играют "
         "цены на нефть и санкции [10, 11]. Российские авторы применяют для прогноза курса многослойные "
         "персептроны и получают ошибку около 6 % [12]."),
    body("Пермская научная школа искусственного интеллекта разработала технологию нейросетевого "
         "моделирования, в которой обученная сеть используется не только для прогноза, но и для "
         "исследования предметной области методом замораживания [2, 3, 5]. В [1] сообщалось, что учет "
         "солнечной активности улучшал нейросетевой прогноз курса доллара; гипотеза о влиянии геомагнитных "
         "бурь на финансовые рынки обсуждалась и в зарубежных работах [13, 14]."),
    body("Цель работы – построить нейросетевую модель курса USD/RUB на данных 2015–2026 гг., выявить "
         "зависимости курса от фундаментальных факторов и проверить на современных данных гипотезу о "
         "влиянии солнечной и геомагнитной активности. В отличие от [1, 12], используются данные после "
         "2022 г., модель сравнивается с наивным прогнозом и проверяется на хронологически отложенной выборке."),

    body("**Постановка задачи и формирование DataSet. **Сначала была проверена постановка, в которой на "
         "вход сети подается текущий курс. Сети всех архитектур дали на тесте среднюю абсолютную ошибку "
         "0,46–0,51 руб., а наивный прогноз «завтра = сегодня» – 0,46 руб.: сеть повторяла последнее "
         "значение курса, а значимость остальных входов была нулевой. Это согласуется с [6–9], поэтому "
         "основная модель строилась как факторная – без прошлых значений курса."),
    body("Входные параметры: X1 – цена нефти Brent, $/барр.; X2 – ключевая ставка Банка России, %; "
         "X3 – индекс МосБиржи IMOEX; X4 – индекс доллара США (Nominal Broad Dollar Index); X5 – ставка "
         "ФРС США, %; X6 – санкционный режим (0 – до 24.02.2022, 1 – после); X7 – день недели; X8 – день "
         "месяца; X9 – число Вольфа (солнечная активность); X10 – максимальный за сутки геомагнитный "
         "индекс Kp. Выход D1 – официальный курс USD/RUB через пять торговых дат (около недели). Все входы "
         "берутся по состоянию на день, предшествующий дате прогноза."),
    body("Данные за январь 2015 – ноябрь 2026 г. собраны из открытых источников: Банк России, МосБиржа, "
         "база FRED, центр GFZ (Потсдам). Из 2939 записей исключены 17 строк с пропусками, 35 строк периода "
         "шока 24.02–30.04.2022 и 17 выбросов (недельное изменение курса больше четырех стандартных отклонений). "
         "2870 примеров перемешаны и разделены на обучающее, валидирующее и тестовое множества (2008, 574 и 288)."),

    body("**Проектирование, обучение и тестирование нейросети. **Персептроны обучались в программе "
         "Нейросимулятор 5 [4] по методике [3] и на Python/Keras (табл. 1). В Нейросимуляторе (масштабирование "
         "в [–1; 1], линейный выходной нейрон) сети с одним скрытым слоем обучались алгоритмом упругого "
         "распространения, а сети с двумя слоями, которые при нем застревали на ошибке около 10 %, – алгоритмом "
         "Левенберга–Марквардта. В Keras (алгоритм Adam, остановка по минимуму ошибки на валидирующем множестве) "
         "каждая архитектура обучалась пять раз, приведены средние значения. Кроме того, сеть проверялась на "
         "«будущем»: обучалась на данных до 01.06.2025 и прогнозировала курс до 27.11.2026 (372 примера)."),
    table_caption("Таблица 1. Средняя относительная ошибка прогноза, %"),
    table([
        ["Модель", "Нейросимулятор 5, тест", "Keras, тест", "Keras, «будущее»"],
        ["10-1-1, сигмоида", "8,77", "6,44", "10,65"],
        ["10-5-1, сигмоида", "3,40", "3,37", "13,33"],
        ["10-10-1, сигмоида", "2,30", "2,82", "11,22"],
        ["10-10-1, гиперб. тангенс", "2,25", "2,74", "12,25"],
        ["10-10-5-1, сигмоида", "1,59", "2,51", "15,22"],
        ["10-20-10-1, сигмоида", "1,42", "2,55", "12,94"],
        ["Линейная регрессия", "–", "6,41", "11,56"],
    ], [3300, 2400, 1700, 2000]),
    empty(),
    body("В обеих программах лучшей по ошибке на валидирующем множестве оказалась сеть 10-10-5-1 с "
         "сигмоидными функциями активации: ошибка на тестовом множестве 1,6 % (1,14 руб.) в Нейросимуляторе "
         "и 2,5 % (1,85 руб.) в Keras, в 2,5–4 раза меньше, чем у линейной регрессии (рис. 1). У сети 10-20-10-1 "
         "ошибка обучения втрое меньше ошибки на тестирующем множестве – признак переобучения."),
    figure(FIG / "fig1_test.png", 6.0),
    caption("Рисунок 1. Обучение сети 10-10-5-1 в Нейросимуляторе 5 (а) и прогнозы на примерах "
            "тестового множества (б)"),

    body("**Исследование предметной области. **Значимость входов в Keras оценивалась по росту ошибки при "
         "перемешивании значений параметра (рис. 2): наиболее значимы ставка ФРС (35 %), санкционный режим, "
         "ключевая ставка и индекс МосБиржи (около 15 %), индекс доллара и нефть (около 10 %). Нейросимулятор 5 "
         "выделил те же параметры, но первыми поставил санкционный режим (37 %) и ключевую ставку (27 %): они и "
         "ставка ФРС изменились почти одновременно в 2022 г., и сети делят их вклад по-разному. Значимость "
         "космических (X9, X10) и календарных (X7, X8) параметров в обеих программах не превышает 1 %, а их "
         "исключение из входов не увеличило ошибку (2,48 % против 2,57 %)."),
    figure(FIG / "fig2_importance.png", 5.0),
    caption("Рисунок 2. Значимость входных параметров нейросетевой модели"),

    body("Методом замораживания для трех опорных дней (15.05.2019, 12.07.2023, 18.11.2026) изменялся один "
         "параметр при фиксированных остальных (рис. 3; в Keras – среднее по пяти сетям). Рост ставки ФРС от 0 "
         "до 5,3 % в обеих программах повышает прогноз курса примерно с 60 до 81–110 руб.: дорогой доллар на "
         "мировом рынке означает слабый рубль. Зависимость от ключевой ставки неустойчива: в Keras для 2019 г. "
         "ее рост укрепляет рубль (с 73 до 56 руб.), в остальных случаях прогноз растет вместе со ставкой. "
         "Вероятная причина – обратная связь: в 2023–2024 гг. Банк России повышал ставку в ответ на ослабление "
         "рубля, и сети усвоили совместное движение, а не причинную связь."),
    body("Влияние нефти в Keras не превышает 6 руб., а в Нейросимуляторе его направление различается по "
         "опорным дням: связь «дорогая нефть – крепкий рубль» [10] устойчиво не проявилась, ее эффект, "
         "по-видимому, учитывают ставки и санкционный режим. Число Вольфа и индекс Kp в Keras меняют прогноз "
         "не более чем на 1,2 руб., т.е. меньше ошибки модели, в Нейросимуляторе – не более чем на 2 руб. "
         "(лишь для дня 12.07.2023 число Вольфа дает 6 руб.). Высокая парная корреляция числа Вольфа с курсом "
         "(0,60) оказалась ложной: максимум солнечного цикла в 2024 г. совпал с ослаблением рубля."),
    figure(FIG / "fig3_freezing.png", 5.4),
    caption("Рисунок 3. Зависимость прогноза курса от ставки ФРС (а), ключевой ставки (б), "
            "цены нефти (в) и числа Вольфа (г)"),

    body("Ограничения модели. Тестовые примеры выбирались случайно, и у каждого из них в обучающем множестве "
         "есть «соседи» по времени. На хронологически отложенной выборке ошибка выше – 11–15 % (у линейной "
         "регрессии 11,6 %): в незнакомом режиме сеть прогнозирует плохо. Исключение ключевой ставки снижает "
         "эту ошибку до 9,3 %. Ставка ФРС меняется ступенчато и может служить для сети маркером периода."),

    body("**Заключение. **Построена нейросетевая модель курса USD/RUB на неделю вперед по десяти факторам "
         "со средней ошибкой на тестовом множестве 1,6 % в Нейросимуляторе 5 и 2,5 % в Keras, что в 2,5–4 раза "
         "меньше, чем у линейной регрессии. Обе программы выбрали одну архитектуру (10-10-5-1) и выделили одни "
         "и те же значимые параметры: ставку ФРС, санкционный режим, ключевую ставку и индекс МосБиржи. "
         "Методом замораживания выявлено, что рост ставки ФРС ослабляет рубль, а связь с ключевой ставкой "
         "неустойчива. Влияние солнечной и геомагнитной активности, отмеченное в [1], на данных 2015–2026 гг. не "
         "подтвердилось. Показано также, что по прошлому курсу нейросеть прогнозирует не лучше наивного "
         "прогноза. Модель может применяться для сценарного анализа – оценки курса при заданных значениях "
         "ставок, цены нефти и фондового индекса, – но не для спекулятивной торговли. Код и данные: "
         "https://github.com/lesh4igon1n/usdrub-neuro."),
    empty(),
    p("**Библиографический список**", CENTER),
]

refs = [
    "Ясницкий Л.Н., Бондарь В.В., Бурдин С.Н. и др. Пермская научная школа искусственного интеллекта "
    "и ее инновационные проекты / под ред. Л.Н. Ясницкого. 2-е изд., доп. М.; Ижевск: НИЦ «Регулярная "
    "и хаотическая динамика», 2008. 75 с.",
    "Ясницкий Л.Н., Богданов К.В., Черепанов Ф.М. Технология нейросетевого моделирования и обзор работ "
    "Пермской научной школы искусственного интеллекта // Фундаментальные исследования. 2013. № 1-3. С. 736–740.",
    "Ясницкий Л.Н. Интеллектуальные системы. М.: Лаборатория знаний, 2016. 221 с.",
    "Черепанов Ф.М., Ясницкий Л.Н. Нейросимулятор 4.0. Свидетельство о регистрации программы для ЭВМ "
    "RUS 2014612546. Заявка № 2014610341 от 15.01.2014.",
    "Yasnitsky L.N., Yasnitsky V.L., Alekseev A.O. The Complex Neural Network Model for Mass Appraisal "
    "and Scenario Forecasting of the Urban Real Estate Market Value That Adapts Itself to Space and Time "
    "// Complexity. 2021. Vol. 2021. Article ID 5392170. DOI: 10.1155/2021/5392170.",
    "Meese R.A., Rogoff K. Empirical exchange rate models of the seventies: do they fit out of sample? "
    "// Journal of International Economics. 1983. Vol. 14, no. 1–2. P. 3–24.",
    "Rossi B. Exchange rate predictability // Journal of Economic Literature. 2013. Vol. 51, no. 4. P. 1063–1119.",
    "Cheung Y.-W., Chinn M.D., Garcia Pascual A., Zhang Y. Exchange rate prediction redux: new models, "
    "new data, new currencies // Journal of International Money and Finance. 2019. Vol. 95. P. 332–362.",
    "Pfahler J.F. Exchange rate forecasting with advanced machine learning methods // Journal of Risk "
    "and Financial Management. 2022. Vol. 15, no. 1. Art. 2.",
    "Dreger C., Kholodilin K.A., Ulbricht D., Fidrmuc J. Between the hammer and the anvil: the impact of "
    "economic sanctions and oil prices on Russia's ruble // Journal of Comparative Economics. 2016. "
    "Vol. 44, no. 2. P. 295–308.",
    "Itskhoki O., Mukhin D. Sanctions and the exchange rate // NBER Working Paper no. 30009. 2022.",
    "Бакуменко Л.П., Липатова И.А. Прогнозирование динамики валютного курса с использованием "
    "эконометрических методов и искусственных нейронных сетей // Вестник НГУЭУ. 2023. № 4. С. 94–108.",
    "Krivelyova A., Robotti C. Playing the field: geomagnetic storms and the stock market // Federal "
    "Reserve Bank of Atlanta Working Paper 2003-5. 2003.",
    "Novy-Marx R. Predicting anomaly performance with politics, the weather, global warming, sunspots, "
    "and the stars // Journal of Financial Economics. 2014. Vol. 112, no. 2. P. 137–146.",
]
content += [bib(r) for r in refs]

content += [
    empty(),
    heading_title("NEURAL NETWORK MODELING OF THE RUBLE TO US DOLLAR EXCHANGE RATE: "
                  "FUNDAMENTAL AND SPACE FACTORS"),
    author("Aleksei [[M.]] Igonin"),
    affil("HSE University,"),
    affil("Str. Studencheskaya, 38, Perm, Russia, 614070"),
    email("lesha1gonin@gmail.com"),
    abstract(
        "The article describes a neural network model that forecasts the official USD/RUB exchange rate one "
        "week ahead using ten factors: the Brent oil price, the Bank of Russia key rate, the MOEX index, "
        "the US dollar index, the Federal Reserve rate, the sanctions regime, calendar and space factors. "
        "The model was built on 2015–2026 data in the Neurosimulator 5 program and reproduced in Python/Keras. "
        "The mean relative error on the test set was 1.6 % (Neurosimulator 5) and 2.5 % (Keras). Dependencies between the exchange rate and the "
        "factors were studied by the freezing method. The influence of solar and geomagnetic activity on the "
        "exchange rate, reported earlier by the Perm scientific school of artificial intelligence, was not "
        "confirmed on recent data."),
    abstract("**Keywords**: neural networks, perceptron, ruble exchange rate, forecasting, freezing method, "
             "solar activity.", last=True),
]


# ------------------------------------------------------------------ сборка
def build():
    tmp = Path(tempfile.mkdtemp())
    with zipfile.ZipFile(TEMPLATE) as z:
        z.extractall(tmp)
    doc = (tmp / "word/document.xml").read_text(encoding="utf8")
    head = doc[: doc.index("<w:body>") + len("<w:body>")]
    sect = re.findall(r"<w:sectPr[^>]*>.*?</w:sectPr>", doc, flags=re.S)[-1]
    xml = head + "".join(content) + sect + "</w:body></w:document>"
    (tmp / "word/document.xml").write_text(xml, encoding="utf8")

    rels_p = tmp / "word/_rels/document.xml.rels"
    rels = rels_p.read_text(encoding="utf8")
    # убираем картинки и ссылки шаблона, они больше не используются
    rels = re.sub(r'<Relationship [^>]*Type="[^"]*/(image|hyperlink)"[^>]*/>', "", rels)
    for f in (tmp / "word/media").glob("*"):
        f.unlink()
    for rid, src, name in IMAGES:
        shutil.copy(src, tmp / "word/media" / name)
        rels = rels.replace("</Relationships>",
                            f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/'
                            f'officeDocument/2006/relationships/image" Target="media/{name}"/></Relationships>')
    rels_p.write_text(rels, encoding="utf8")

    # колонтитулы/сноски шаблона не трогаем; собираем архив без записей-папок
    OUT.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        ct = tmp / "[Content_Types].xml"
        z.write(ct, "[Content_Types].xml")
        for f in sorted(tmp.rglob("*")):
            if f.is_file() and f != ct:
                z.write(f, f.relative_to(tmp).as_posix())
    shutil.rmtree(tmp)
    print("Готово:", OUT)


if __name__ == "__main__":
    build()
