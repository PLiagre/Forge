"""Le plan de Chambéry en 1400, dessiné à la main : rues, murs, château, bâtiments communs, champs.

Repère : x vers l'est, y vers le nord, en mètres, depuis le milieu de la place Saint-Léger. `site_de_chambery.py` pose ce
dessin sur le vrai relief et en tire les lots. Un bâtiment se dit par le milieu de son emprise et son lacet `cap`, en degrés,
dans le sens des aiguilles vu du ciel : à 0 sa façade regarde le sud. Un mur a son dehors à droite quand on le suit.
"""

NIVEAU_DU_CHATEAU = 325.0
PLACE = [(-56, -17), (54, -14), (58, 17), (-54, 15)]
AXE_DE_L_EPERON = [(-322, -640), (-296, -430), (-262, -260), (-246, -96)]
EAU = [(1000, 372), (800, 352), (620, 318), (430, 300), (250, 284), (90, 268), (-40, 266), (-190, 292), (-360, 340), (-560, 362), (-780, 420), (-1000, 470)]
LARGEUR_EAU = 15.0
FOSSE = {"y": -241.5, "largeur": 17.0, "fond": NIVEAU_DU_CHATEAU - 9}
TERRASSES = [{"nom": "Terrasse du couchant", "contour": [(-150, -72), (-115, -66), (-110, -143), (-148, -149)], "niveau": 286.0}]

# Nom, sorte, largeur, points. Peu de croisements francs : les ruelles se décalent d'une rue à l'autre.
RUES = [
    ("Grande rue du couchant", "principale", 6.4, [(-54, -1), (-94, -9), (-130, -26)]),
    ("Grande rue du levant", "principale", 6.6, [(55, 2), (100, 12), (152, 6), (206, -9), (262, -8), (331, -24)]),
    ("Rue du pont", "principale", 6.2, [(-22, 14), (-35, 58), (-22, 106), (-36, 156), (-28, 212)]),
    ("Rue de la Reine", "principale", 6.0, [(14, -14), (4, -54), (20, -104), (5, -150), (12, -190)]),
    ("Rue Croix-d'Or", "ruelle", 4.8, [(-31, 66), (30, 58), (92, 72), (152, 64), (216, 79), (266, 56), (302, -14)]),
    ("Rue Basse", "ruelle", 4.4, [(-24, 124), (40, 139), (104, 129), (170, 142), (230, 118), (264, 58)]),
    ("Rue des Tanneurs", "ruelle", 4.6, [(-29, 90), (-78, 84), (-116, 50), (-104, 8), (-92, -9)]),
    ("Ruelle du rempart", "ruelle", 3.8, [(-32, 172), (-78, 152), (-110, 104), (-114, 52)]),
    ("Rue Juiverie", "ruelle", 4.6, [(-92, -10), (-86, -48), (-40, -66), (10, -58), (68, -74), (128, -61), (190, -75), (246, -57), (290, -17)]),
    ("Rue des Prêcheurs", "ruelle", 4.4, [(-87, -44), (-98, -88), (-58, -126), (10, -117), (76, -129), (142, -115), (206, -124), (246, -96), (250, -58)]),
    ("Ruelle du Puits", "ruelle", 3.6, [(80, 8), (73, 38), (80, 68)]),
    ("Ruelle des Forges", "ruelle", 3.8, [(142, 8), (150, 36), (143, 66)]),
    ("Ruelle du Levant", "ruelle", 3.6, [(206, -8), (197, 30), (206, 76)]),
    ("Ruelle des Cordeliers", "ruelle", 3.6, [(46, 62), (55, 98), (48, 137)]),
    ("Ruelle des Merciers", "ruelle", 3.6, [(112, 69), (103, 100), (112, 131)]),
    ("Ruelle du Four", "ruelle", 3.6, [(180, 71), (187, 104), (178, 140)]),
    ("Ruelle du Guet", "ruelle", 3.6, [(78, 133), (87, 186)]),
    ("Ruelle des Arbalétriers", "ruelle", 3.6, [(142, 137), (135, 186)]),
    ("Ruelle du Sel", "ruelle", 3.6, [(42, -14), (49, -40), (43, -66)]),
    ("Ruelle des Clercs", "ruelle", 3.8, [(104, 11), (96, -28), (104, -66)]),
    ("Ruelle du Lion", "ruelle", 3.6, [(166, 3), (173, -36), (165, -69)]),
    ("Ruelle des Jardins", "ruelle", 3.6, [(228, -9), (219, -40), (228, -63)]),
    ("Ruelle Saint-Antoine", "ruelle", 3.8, [(-18, -62), (-27, -94), (-20, -121)]),
    ("Ruelle du Vinaigre", "ruelle", 3.6, [(80, -72), (88, -98), (79, -128)]),
    ("Ruelle des Tisserands", "ruelle", 3.6, [(150, -65), (143, -94), (152, -117)]),
    ("Ruelle du Colombier", "ruelle", 3.6, [(44, -123), (37, -166)]),
    ("Ruelle du Pré", "ruelle", 3.6, [(110, -122), (119, -160)]),
    ("Montée du château", "montee", 5.0, [(-130, -26), (-156, -58), (-172, -112), (-181, -172), (-190, -232), (-208, -272), (-240, -279), (-247, -266), (-247, -252)]),
    ("Terrasse du couchant", "ruelle", 3.6, [(-164, -84), (-147, -90), (-144, -138)]),
    ("Allée du château", "sentier", 3.4, [(-247, -230), (-250, -196), (-244, -148), (-222, -124)]),
    ("Chemin de Lyon", "chemin", 5.6, [(-28, 212), (-30, 246), (-30, 288), (-64, 326), (-190, 392), (-380, 470), (-620, 560), (-1000, 690)]),
    ("Chemin de Lémenc", "chemin", 4.8, [(-30, 288), (6, 332), (62, 380), (124, 428), (176, 486), (214, 560), (300, 700)]),
    ("Chemin des Bauges", "chemin", 4.8, [(124, 428), (260, 424), (430, 404), (640, 432), (1000, 520)]),
    ("Chemin d'Italie", "chemin", 6.0, [(331, -24), (400, -38), (520, -46), (700, -96), (1000, -210)]),
    ("Chemin de Granier", "chemin", 4.8, [(12, -190), (18, -236), (54, -320), (40, -430), (92, -560), (70, -760), (120, -1000)]),
    ("Chemin du lac", "chemin", 4.6, [(-190, 392), (-330, 560), (-430, 760), (-470, 1000)]),
    ("Chemin des saules", "chemin", 4.2, [(-30, 246), (-140, 262), (-300, 300), (-520, 316), (-760, 350), (-1000, 392)]),
    ("Chemin du moulin", "chemin", 4.2, [(400, -38), (428, 60), (416, 170), (330, 232), (180, 246), (60, 246), (-30, 246)]),
    ("Rue de Lémenc", "ruelle", 4.2, [(62, 380), (118, 362), (196, 372), (262, 424)]),
    ("Ruelle de l'église", "ruelle", 3.8, [(176, 486), (126, 516), (66, 494), (24, 446), (8, 392), (6, 332)]),
]
DU_VILLAGE = ("Chemin de Lémenc", "Rue de Lémenc", "Ruelle de l'église")
# Jusqu'où, depuis leur début, les chemins hors les murs portent des lots.
FAUBOURGS = {"Chemin d'Italie": 190, "Chemin de Lyon": 130, "Chemin de Granier": 130, "Chemin du moulin": 90, "Chemin des saules": 90}

# Les murs partent du fossé du château, enferment la montée, font le tour du bourg et reviennent buter contre la falaise.
_MONTEE = [(-264, -253), (-270, -284), (-241, -297), (-203, -291), (-182, -240), (-173, -182), (-148, -168)]
MURS = [*_MONTEE, (-112, -162), (-66, -176), (12, -190), (84, -184), (168, -176), (268, -150), (320, -92), (331, -24),
        (324, 50), (286, 124), (226, 182), (150, 212), (66, 216), (-28, 212), (-116, 170), (-152, 92), (-172, 26), (-206, -20)]
PORTES = [("Porte du pont", (-28, 212)), ("Porte de Montmélian", (331, -24)), ("Porte Reine", (12, -190))]
# L'enceinte agrandie prend les prés du sud et le faubourg du levant.
MURS_AGRANDIS = [*_MONTEE, (-112, -170), (-72, -206), (18, -238), (130, -252), (250, -240), (362, -202), (440, -124), (464, -42),
                 (466, 34), (424, 122), (336, 188), (238, 210), (150, 212), (66, 216), (-28, 212), (-116, 170), (-152, 92), (-172, 26), (-206, -20)]
PORTES_AGRANDIES = [("Porte du pont", (-28, 212)), ("Porte d'Italie", (464, -42)), ("Porte de Granier", (18, -238))]

# Les quartiers de la ville, chacun à ses gens : son nom, la classe qui y domine, son contour. Ils se touchent et ne se recouvrent
# pas ; le premier qui contient une maison la prend.
ZONES = [
    ("Le Château", "nobles", [(-206, -20), (-172, -66), (-158, -168), (-108, -168), (-104, -66), (-62, -56), (-40, -66), (-38, -19), (-62, -19), (-59, 18), (-62, 30), (-104, 30), (-172, 26)]),
    ("Saint-Léger", "marchands", [(-38, -19), (-40, -66), (10, -58), (68, -74), (128, -61), (166, -69), (173, -36), (166, 3), (158, 34), (150, 64), (92, 72), (30, 58), (-31, 66), (-62, 30), (-59, 18), (-62, -19)]),
    ("Les Prêcheurs", "clercs", [(-104, -66), (-108, -168), (-66, -176), (12, -190), (84, -184), (100, -128), (100, -66), (68, -74), (10, -58), (-40, -66), (-62, -56)]),
    ("Les Tanneurs", "tanneurs", [(-172, 26), (-104, 30), (-62, 30), (-31, 66), (-24, 106), (-28, 212), (-116, 170), (-152, 92)]),
    ("La rue Basse", "artisans", [(-31, 66), (30, 58), (92, 72), (150, 64), (214, 79), (214, 186), (150, 212), (66, 216), (-28, 212), (-24, 106)]),
    ("Les Tisserands", "artisans", [(100, -66), (100, -128), (84, -184), (168, -176), (232, -160), (226, -70), (190, -75), (166, -69), (128, -61)]),
    ("Le Levant", "petites gens", [(166, -69), (190, -75), (226, -70), (232, -160), (268, -150), (320, -92), (331, -24), (324, 50), (286, 124), (226, 182), (214, 186), (214, 79), (150, 64), (158, 34), (166, 3), (173, -36)]),
    ("Le faubourg d'Italie", "paysans", [(331, -24), (320, -92), (440, -160), (640, -120), (640, 60), (520, 260), (330, 260), (286, 124), (324, 50)]),
    ("Le faubourg Granier", "paysans", [(-66, -176), (-90, -420), (160, -420), (168, -176), (84, -184), (12, -190)]),
    ("Le faubourg du Pont", "paysans", [(-116, 170), (-28, 212), (66, 216), (150, 212), (226, 182), (286, 124), (330, 260), (-20, 310), (-200, 440), (-420, 340), (-172, 200)]),
    ("Lémenc", "paysans", [(-20, 310), (330, 260), (420, 460), (240, 620), (-60, 560)]),
]
# Ce qu'est une maison d'après la classe de son quartier : la part de chaque niveau, celle des maisons basses et des maisons hautes ;
# la part des échoppes, en ruelle puis en grande rue, et des étables parmi le reste ; combien on y vit serré.
CLASSES = {
    "nobles": {"niveaux": (0.0, 0.30, 0.70), "bas": 0.03, "haut": 0.76, "echoppes": (0.04, 0.12), "etables": 0.17, "foule": 0.65},
    "marchands": {"niveaux": (0.03, 0.63, 0.34), "bas": 0.02, "haut": 0.68, "echoppes": (0.43, 0.77), "etables": 0.03, "foule": 1.0},
    "clercs": {"niveaux": (0.16, 0.63, 0.21), "bas": 0.06, "haut": 0.40, "echoppes": (0.06, 0.18), "etables": 0.07, "foule": 0.92},
    "artisans": {"niveaux": (0.29, 0.67, 0.04), "bas": 0.06, "haut": 0.38, "echoppes": (0.35, 0.64), "etables": 0.07, "foule": 1.06},
    "tanneurs": {"niveaux": (0.52, 0.46, 0.02), "bas": 0.10, "haut": 0.26, "echoppes": (0.38, 0.55), "etables": 0.06, "foule": 1.1},
    "petites gens": {"niveaux": (0.74, 0.26, 0.0), "bas": 0.24, "haut": 0.20, "echoppes": (0.06, 0.2), "etables": 0.28, "foule": 1.25},
    "paysans": {"niveaux": (0.74, 0.26, 0.0), "bas": 0.70, "haut": 0.0, "echoppes": (0.0, 0.0), "etables": 0.5, "foule": 1.0},
}

COMMUNS = [
    {"sorte": "eglise", "nom": "Saint-Léger", "x": 1, "y": 29.5, "cap": 1, "travees": 6},
    {"sorte": "clocher", "nom": "Clocher de Saint-Léger", "x": 9.4, "y": 24, "cap": 1, "travees": 4, "niveaux": 6},
    {"sorte": "halle", "nom": "La halle", "x": 26, "y": 1, "cap": 91, "fermes": 5},
    {"sorte": "puits", "nom": "Puits de la place", "x": -22, "y": -3, "cap": 20},
    {"sorte": "fontaine", "nom": "Fontaine de la place", "x": -42, "y": 3, "cap": 96},
    {"sorte": "croix", "nom": "Croix de la place", "x": 47, "y": 9, "cap": 15},
    {"sorte": "grenier", "nom": "Grenier de la porte", "x": 313, "y": 6, "cap": 200},
    {"sorte": "four", "nom": "Four banal", "x": -62, "y": 101, "cap": 176},
    {"sorte": "puits", "nom": "Puits des Prêcheurs", "x": 34, "y": -112, "cap": 60},
    {"sorte": "puits", "nom": "Puits de la rue Basse", "x": 134, "y": 144, "cap": 10},
    {"sorte": "moulin", "nom": "Moulin de la Leysse", "x": 74, "y": 256.6, "cap": 2},
    {"sorte": "eglise", "nom": "Saint-Pierre de Lémenc", "x": 92, "y": 450, "cap": 24, "travees": 4},
    {"sorte": "clocher", "nom": "Clocher de Lémenc", "x": 84, "y": 444.5, "cap": 24, "travees": 4, "niveaux": 5},
    {"sorte": "grenier", "nom": "Grenier de Lémenc", "x": 44, "y": 416, "cap": 130},
    {"sorte": "fontaine", "nom": "Bachal de Lémenc", "x": 140, "y": 388, "cap": 80},
    {"sorte": "croix", "nom": "Croix d'Italie", "x": 408, "y": -52, "cap": 10},
    {"sorte": "croix", "nom": "Croix de Lyon", "x": -74, "y": 342, "cap": 40},
]


def tailles(c):
    """La largeur et la profondeur d'un bâtiment commun, en mètres."""
    faire = {"eglise": lambda: (7.5, c["travees"] * 3 + 2.9), "clocher": lambda: (c["travees"] * 1.5,) * 2, "halle": lambda: (9, c["fermes"] * 3),
             "grenier": lambda: (4.8, 5.4), "four": lambda: (3.2, 3.5), "moulin": lambda: (9, 7.5)}
    return faire.get(c["sorte"], lambda: (3.6, 3.6))()


def _tours(etape, niveaux, *ou):
    return [{"etape": etape, "sorte": "tour_ronde", "x": x, "y": y, "cap": cap, "niveaux": niveaux} for x, y, cap in ou]


# La forteresse, étape par étape. Un ouvrage dit l'étape qui le bâtit ; `jusqu_a`, la dernière où il tient encore.
FORTERESSE = {
    "nom": "Château des comtes", "niveau": NIVEAU_DU_CHATEAU, "cour": [(-206, -104), (-224, -74), (-258, -70), (-284, -96), (-294, -152), (-286, -204), (-258, -226), (-236, -228), (-214, -210), (-204, -158)],
    "etapes": ["La tour et le logis", "L'enceinte", "Les tours et la chapelle", "Le donjon et la grande porte", "La citadelle"],
    "ouvrages": [
        {"etape": 1, "sorte": "tour_carree", "x": -213, "y": -112, "cap": 94, "travees": 5, "niveaux": 5},
        {"etape": 1, "jusqu_a": 3, "sorte": "logis", "x": -236, "y": -162, "cap": 4, "travees": 8, "niveaux": 2, "tourelle": False},
        {"etape": 1, "jusqu_a": 1, "sorte": "courtine", "points": [(-230, -168), (-212, -172), (-204, -158), (-206, -114)]},
        {"etape": 2, "sorte": "courtine", "points": [(-204, -158), (-206, -104)]},
        {"etape": 1, "sorte": "pont", "x": -247, "y": FOSSE["y"], "cap": 270, "arches": 2},
        {"etape": 2, "sorte": "courtine", "points": [(-206, -104), (-224, -74), (-258, -70), (-284, -96), (-294, -152), (-286, -204), (-258, -226), (-250.9, -227.3)]},
        {"etape": 2, "sorte": "courtine", "points": [(-243.1, -227.3), (-236, -228), (-214, -210), (-204, -158)]},
        {"etape": 2, "jusqu_a": 3, "sorte": "porte", "x": -247, "y": -226.5, "cap": 0, "niveaux": 3, "flanquee": False},
        *_tours(3, 4, (-206, -104, 70), (-224, -74, 30), (-258, -70, 340), (-284, -96, 300), (-286, -204, 240), (-214, -210, 120)),
        {"etape": 3, "sorte": "chapelle", "x": -270, "y": -182, "cap": 186, "travees": 3},
        {"etape": 4, "sorte": "donjon", "x": -246, "y": -152, "cap": 180, "travees": 7, "niveaux": 6},
        {"etape": 4, "sorte": "logis", "x": -221, "y": -140, "cap": 92, "travees": 11, "niveaux": 3, "tourelle": True},
        {"etape": 4, "sorte": "porte", "x": -247, "y": -226.5, "cap": 0, "niveaux": 4, "flanquee": True},
        {"etape": 5, "sorte": "grosse_tour", "x": -294, "y": -152, "cap": 270, "niveaux": 5},
        {"etape": 5, "sorte": "grosse_tour", "x": -204, "y": -158, "cap": 90, "niveaux": 5},
        {"etape": 5, "sorte": "porte", "x": -247, "y": -262, "cap": 0, "niveaux": 3, "flanquee": True},
    ],
}

# La carrière : une entaille au niveau de la route, taillée dans le coteau. Son front regarde le nord ; `pierre_kg`, ce que le
# coteau derrière elle peut encore donner.
CARRIERE = {"nom": "Carrière de Granier", "x": 80, "y": -468, "cap": 0, "largeur_m": 44, "profondeur_m": 42, "z": 300.5, "pierre_kg": 380000000}

# Les quartiers de labour : ce qu'ils portent, leur contour. Le sens des sillons est celui de leur premier côté.
CHAMPS = [
    ("chaume", [(-560, 384), (-424, 352), (-318, 372), (-420, 428)]), ("labour", [(-392, 336), (-240, 306), (-206, 366), (-318, 372)]),
    ("semis", [(-346, 486), (-214, 414), (-118, 382), (-66, 436), (-236, 524)]), ("chaume", [(-306, 566), (-236, 524), (-66, 436), (-24, 506), (-246, 646)]),
    ("labour", [(276, 440), (412, 418), (424, 484), (294, 514)]), ("chaume", [(434, 418), (602, 442), (592, 524), (436, 494)]),
    ("semis", [(480, -4), (640, -44), (660, 58), (500, 100)]), ("chaume", [(500, 112), (662, 70), (690, 172), (520, 212)]),
    ("labour", [(478, -72), (650, -106), (640, -196), (470, -164)]), ("chaume", [(-520, 206), (-330, 184), (-300, 280), (-500, 298)]),
    ("semis", [(-540, 84), (-350, 62), (-330, 170), (-522, 192)]), ("labour", [(150, -334), (292, -304), (272, -404), (140, -424)]),
    ("semis", [(690, -132), (860, -186), (850, -290), (664, -226)]), ("chaume", [(-770, 366), (-588, 384), (-600, 470), (-760, 456)]),
    ("labour", [(-560, -60), (-400, -70), (-372, 44), (-540, 66)]), ("chaume", [(676, 78), (850, 40), (872, 150), (704, 180)]),
    ("semis", [(612, 444), (800, 470), (786, 560), (602, 526)]),
]
