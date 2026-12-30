using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using UnityEngine;

namespace Forge.Pont {
    // Le terrain de la carte, levé d'un seul tenant depuis la carte servie (`GET /carte` : les cellules, leur relief) et
    // la forme de leurs lieux (`GET /formes`). Rien ici ne touche un objet d'Unity : le levé part hors du fil principal.
    // Les lieux sont numérotés dans l'ordre des cellules servies, puis par rang dans la cellule. Trois grilles couvrent
    // le même rectangle, la boîte des lieux bordée de mer :
    // - les lieux : un texel tous les `Pas` km, 0 pour la mer, sinon le numéro du lieu + 1. Un texel est au lieu dont
    //   un polygone contient son centre (règle pair-impair, trous compris), et à la cellule de ce lieu. Un lieu plus
    //   petit qu'un texel en reçoit un quand même, pris à la mer ou à un voisin qui en garde : aucun lieu servi ne
    //   disparaît. Le bord commun de deux lieux est servi deux fois, une par lieu, et si les deux tracés s'écartent ou
    //   se recouvrent, celui du lieu du plus petit numéro fait foi. Il garde les texels recouverts, et la mer prise
    //   entre les deux tracés va à l'autre ;
    // - les bords : pour chaque texel, la distance au plus proche bord de son lieu (pour la mer, au plus proche
    //   rivage), et la distance à la plus proche côte. Ces distances se mesurent aux côtés servis eux-mêmes, pas à
    //   la grille : un trait tiré d'elles reste net bien en dessous du texel ;
    // - le large : tous les `PasDuLarge` km, combien la mer y est loin de toute terre, et ce qui est au-delà de la carte.
    // Les hauteurs du sol ne se lèvent pas ici : ce sont celles du vrai relief (`ReliefDeCarte`), donné au levé. Sans lui, la
    // terre est plate.
    // Les frontières ne sont pas levées : elles dépendent de qui tient chaque lieu, et se mesurent à la demande dans une
    // grille de plus (`Frontieres`), aux mêmes côtés. La marque d'une cellule se mesure de même (`Marque`), à ses côtés
    // avec tout ce qui n'est pas elle, la mer comprise. Rien ici ne se dessine sans les formes : sans elles, pas de terrain.
    // La carte servie s'arrête quelque part sur la terre (l'est de l'Anatolie, le sud de l'Égypte, le nord de la Norvège) : les côtés qui
    // l'y coupent sont droits. Au sud et à l'est, ils sont posés sur l'enveloppe convexe de toutes les terres, qu'ils couvrent sur des
    // centaines de km, quand une vraie côte ne la touche qu'en quelques caps : une arête de l'enveloppe longue d'au moins `ARETE_MIN_KM`,
    // couverte au moins à `COUVERTURE_MIN` par des côtés qui en sont à moins de `ECART_DE_COUPE_KM`, est une coupe. Au nord, la coupe suit
    // un parallèle et rentre sous l'enveloppe convexe : elle s'y reconnaît à ses traits, que se partagent les côtés de plusieurs lieux
    // alignés au mètre près sur au moins `TAILLE_MIN_KM`, ce qu'aucune côte ne fait ; l'enveloppe y rentre pour passer par eux. Ces
    // côtés sont `Coupes`. La mer qui est hors de l'enveloppe et plus près d'une coupe que de toute autre arête est hors
    // de la carte (`HorsCarteEn`) : le dessin y met du papier, et la terre ne plonge pas vers elle comme vers une côte.
    // La terre proche d'une coupe s'estompe vers ce papier (`EstompeEn`) : la carte ne s'arrête pas sur un trait droit.
    // Au-delà du rectangle levé, une jupe plate (`Jupe`) prolonge le bord, mer ou papier, aussi loin que la vue porte.
    public sealed class TerrainDeCarte {
        public const float MARGE_DE_MER_KM = 160f, PAS_MINIMAL_KM = 1f;
        public const int COTE_MAXIMAL = 4096, TEXELS_PAR_LARGE = 2;
        // La mer fonce sur LARGE_KM, vite près du rivage puis de moins en moins, et se lisse sur FLOU_DE_MER_KM. Les deux ensemble
        // tiennent dans la marge : au bord du rectangle, c'est le grand large.
        private const double LARGE_KM = 130, FLOU_DE_MER_KM = 7;
        // Les classes de relief que le monde sert pour ses cellules, du marais à la haute montagne : la seule vérité du jeu.
        public static readonly IReadOnlyList<string> CLASSES = new List<string> { "marais", "plaine", "colline", "montagne", "haute_montagne" }.AsReadOnly();
        // Deux tracés du même bord s'écartent de moins de deux fois FENTE_KM : une mer plus étroite entre deux lieux
        // est une fente du service, et se comble.
        public const float FENTE_KM = 1.3f;
        // Au-delà de sa portée, une distance ne se mesure plus : elle vaut la portée.
        public const float PORTEE_DES_BORDS_KM = 12f, PORTEE_DES_FRONTIERES_KM = 16f, PORTEE_DE_LA_MARQUE_KM = 16f;
        // Une coupe de la carte : une arête de l'enveloppe d'au moins ARETE_MIN_KM, couverte à COUVERTURE_MIN par des côtés
        // à moins de ECART_DE_COUPE_KM d'elle.
        public const double ARETE_MIN_KM = 30, COUVERTURE_MIN = 0.5, ECART_DE_COUPE_KM = 1;
        // Ou un trait en deçà d'elle, à POCHE_KM au plus : au moins COTES_ALIGNES côtés d'au moins COTE_DROIT_KM, posés sur la même droite à ALIGNE_KM près,
        // qui en couvrent TAILLE_MIN_KM.
        // Il se cherche sur la droite de ses plus longs côtés, d'au moins COTE_REPERE_KM.
        public const double POCHE_KM = 300, COTE_DROIT_KM = 4, COTE_REPERE_KM = 12, ALIGNE_KM = 0.004, TAILLE_MIN_KM = 90; public const int COTES_ALIGNES = 3;
        // Les arêtes non couvertes, entre deux coupes, sur moins de COMBLE_MAX_KM : au-delà de la carte comme elles. Entre deux traits, l'enveloppe y suit les côtés
        // d'au moins COTE_DU_COMBLE_KM qui courent à moins de ECART_DU_COMBLE_KM d'elle, dans le même sens.
        public const double COMBLE_MAX_KM = 800, COTE_DU_COMBLE_KM = 8, ECART_DU_COMBLE_KM = 12;
        // Sur cette distance d'une coupe, la terre s'estompe vers le papier d'au-delà : plus la terre en est proche, plus elle s'efface. Assez
        // courte pour qu'une province du bord, comme celle du Caire, garde sa couleur et ses frontières.
        public const float PORTEE_DE_L_ESTOMPE_KM = 25f;
        // De part et d'autre d'une coupe, la mer et le papier se fondent sur cette distance ; au bout d'une coupe, au large, sur la seconde.
        public const float FONDU_DU_PAPIER_KM = 12f, FONDU_AU_LARGE_KM = 70f;
        private const byte SUR_LA_COUPE = 128;
        public const byte AU_LOIN = 255; // l'octet d'une distance au moins égale à la portée
        private const int BANDE = 64; // les lignes de texels qu'une même tâche mesure

        // Un morceau de côté servi qui sépare deux lieux sur la grille : celui qui le sert, celui d'en face (0 pour la
        // mer), en numéros de texel, et ses deux bouts en texels.
        private struct Morceau { public ushort Dedans, Dehors; public float Ax, Az, Bx, Bz; }
        // Les deux lieux les plus proches d'un texel de mer : leur numéro, leur distance, et vers où ils sont.
        private struct Proches { public int R1, R2; public double D1, X1, Z1, D2, X2, Z2; }

        private readonly ushort[] lieux; private readonly int[] texels; private readonly byte[] large;
        private readonly byte[] bords; private readonly Morceau[] morceaux; private readonly RectInt[] zones;
        // La cellule de chaque numéro de texel (0 pour la mer, sinon le rang servi + 1), le premier lieu de chaque
        // cellule (le dernier élément compte tous les lieux), le rang servi de chaque lieu dans sa cellule, et la boîte
        // de chaque cellule en texels.
        private readonly ushort[] cellulesDesNumeros; private readonly int[] premiers, rangs; private readonly RectInt[] zonesDesCellules;
        private readonly double minX, minZ, pas;
        // Deux octets par texel du large : où la mer se tient par rapport à une coupe, `SUR_LA_COUPE` sur elle, 255 à `FONDU_DU_PAPIER_KM` au-delà,
        // hors de la carte, et 0 à autant en deçà, comme partout ailleurs ; puis sa proximité à la coupe, de 255
        // sur elle à 0 à la marge de mer, et 255 en deçà d'elle, là où la terre s'estompe. Et les côtés qui coupent la carte, en km locaux : (ax, az, bx, bz).
        private readonly byte[] horsCarte; private readonly Vector4[] coupes;
        // Un octet par texel du large : à terre, sa proximité à la plus proche coupe, de 255 sur elle à 0 à `PORTEE_DE_L_ESTOMPE_KM` ;
        // 255 sur la mer hors de la carte, 0 sur toute autre mer. Et chaque tronçon de l'enveloppe au-delà de la carte : son
        // milieu et la direction de son arête, dans le sens de l'enveloppe (le dehors est à droite).
        private readonly byte[] estompe;

        public PointCarte Origine { get; }
        // La boîte des lieux, en km locaux, sans la marge de mer.
        public Bounds Boite { get; }
        public int Largeur { get; }
        public int Hauteur { get; }
        public float Pas { get; }
        public float PasDuLarge => Pas * TEXELS_PAR_LARGE;
        public int LargeurDuLarge => Largeur / TEXELS_PAR_LARGE;
        public int HauteurDuLarge => Hauteur / TEXELS_PAR_LARGE;
        // Le vrai relief sous la carte.
        public ReliefDeCarte Relief { get; }
        // Le coin sud-ouest du rectangle, en km locaux : le texel (0, 0) part de là, vers l'est puis vers le nord.
        public Vector2 Coin => new Vector2((float)minX, (float)minZ);
        // Le numéro de chaque texel : 0 pour la mer, sinon le lieu + 1.
        public IReadOnlyList<ushort> Lieux => lieux;
        // Un octet par texel du large : 0 à terre et au rivage, 255 au grand large.
        public IReadOnlyList<byte> Large => large;
        // Deux octets par texel : la distance au bord de son lieu, puis à la côte (`Distance` les rend en km).
        public IReadOnlyList<byte> Bords => bords;
        // Combien de morceaux de côtés séparent deux lieux, ou un lieu et la mer.
        public int Separations => morceaux.Length;
        public int NombreDeLieux => texels.Length;
        // Le premier lieu de la cellule de ce rang servi, et combien elle en a : ses lieux se suivent, par rang.
        public int PremierLieuDe(int rang) => premiers[rang];
        public int LieuxDe(int rang) => premiers[rang + 1] - premiers[rang];
        // Le rang servi de la cellule d'un lieu, et le rang du lieu dans sa cellule.
        public int CelluleDuLieu(int lieu) => cellulesDesNumeros[lieu + 1] - 1;
        public int RangDuLieu(int lieu) => rangs[lieu];
        // Le lieu de ce rang dans la cellule de ce rang servi ; -1 si elle n'en sert pas.
        public int LieuDe(int rangDeCellule, long rangDuLieu) {
            for (int l = premiers[rangDeCellule]; l < premiers[rangDeCellule + 1]; l++) if (rangs[l] == rangDuLieu) return l;
            return -1;
        }
        // Combien de texels porte un lieu, et la cellule de ce rang servi : la somme de ses lieux.
        public int TexelsDuLieu(int lieu) => texels[lieu];
        public int TexelsDe(int rang) { int somme = 0; for (int l = premiers[rang]; l < premiers[rang + 1]; l++) somme += texels[l]; return somme; }
        // Les texels où un lieu, ou la cellule de ce rang servi, peut se trouver, et ceux de tout le terrain.
        public RectInt ZoneDuLieu(int lieu) => zones[lieu];
        public RectInt ZoneDe(int rang) => zonesDesCellules[rang];
        public RectInt Tout => new RectInt(0, 0, Largeur, Hauteur);
        internal ushort[] TexelsDesLieux => lieux;
        // La cellule de chaque numéro de texel : 0 pour la mer, sinon le rang servi + 1.
        internal ushort[] CellulesDesNumeros => cellulesDesNumeros;
        internal byte[] TexelsDesBords => bords;
        internal byte[] TexelsDuLarge => large;
        internal byte[] TexelsHorsCarte => horsCarte;
        // Les côtés de lieux qui coupent la carte sur la terre, en km locaux : (ax, az, bx, bz).
        public IReadOnlyList<Vector4> Coupes => coupes;
        internal byte[] TexelsDeLEstompe => estompe;
        // Sous un point en km locaux, de 0 à 1, combien la terre s'estompe vers le papier d'une coupe : 1 sur elle et au-delà,
        // 0 à `PORTEE_DE_L_ESTOMPE_KM` d'elle et sur toute mer de la carte. 0 hors du rectangle.
        public float EstompeEn(float x, float z) {
            int i = (int)Math.Floor((x - minX) / (pas * TEXELS_PAR_LARGE)), j = (int)Math.Floor((z - minZ) / (pas * TEXELS_PAR_LARGE));
            return i >= 0 && j >= 0 && i < LargeurDuLarge && j < HauteurDuLarge ? estompe[j * LargeurDuLarge + i] / 255f : 0f;
        }
        // La mer sous un point en km locaux est-elle hors de la carte, au-delà d'une coupe ? Faux à terre et hors du rectangle.
        public bool HorsCarteEn(float x, float z) {
            int i = (int)Math.Floor((x - minX) / (pas * TEXELS_PAR_LARGE)), j = (int)Math.Floor((z - minZ) / (pas * TEXELS_PAR_LARGE));
            return i >= 0 && j >= 0 && i < LargeurDuLarge && j < HauteurDuLarge && horsCarte[2 * (j * LargeurDuLarge + i)] >= SUR_LA_COUPE;
        }

        private TerrainDeCarte(PointCarte origine, Bounds boite, int largeur, int hauteur, double pas, double minX, double minZ, ushort[] lieux, int[] texels, byte[] large, byte[] bords, Morceau[] morceaux, RectInt[] zones,
            ushort[] cellulesDesNumeros, int[] premiers, int[] rangs, RectInt[] zonesDesCellules, byte[] horsCarte, Vector4[] coupes, byte[] estompe, ReliefDeCarte relief) {
            this.horsCarte = horsCarte; this.coupes = coupes; this.estompe = estompe;
            Origine = origine; Boite = boite; Largeur = largeur; Hauteur = hauteur; Pas = (float)pas; this.pas = pas; this.minX = minX; this.minZ = minZ;
            this.lieux = lieux; this.texels = texels; this.large = large; this.bords = bords; Relief = relief; this.morceaux = morceaux; this.zones = zones;
            this.cellulesDesNumeros = cellulesDesNumeros; this.premiers = premiers; this.rangs = rangs; this.zonesDesCellules = zonesDesCellules;
        }

        // Le lieu du texel sous un point en km locaux : 0 pour la mer ou hors du rectangle, sinon le lieu + 1.
        public ushort LieuEn(float x, float z) {
            int i = (int)Math.Floor((x - minX) / pas), j = (int)Math.Floor((z - minZ) / pas);
            return i < 0 || j < 0 || i >= Largeur || j >= Hauteur ? (ushort)0 : lieux[j * Largeur + i];
        }
        // La cellule de ce même texel : 0 pour la mer ou hors du rectangle, sinon le rang servi + 1.
        public ushort CelluleEn(float x, float z) => cellulesDesNumeros[LieuEn(x, z)];

        // La distance en km que dit l'octet d'une grille de distances : son carré, pour que les petites distances, celles
        // qui placent un trait, soient les plus fines. `AU_LOIN` rend la portée.
        public static float Distance(byte code, float portee) => portee * (code / 255f) * (code / 255f);
        // Sous un point en km locaux, la distance au plus proche bord du lieu du texel, puis à la plus proche côte ;
        // hors du rectangle, la portée.
        public float BordEn(float x, float z) => Distance(Octet(bords, 2, 0, x, z), PORTEE_DES_BORDS_KM);
        public float CoteEn(float x, float z) => Distance(Octet(bords, 2, 1, x, z), PORTEE_DES_BORDS_KM);
        // La même lecture dans une grille mesurée par `Frontieres`, puis par `Marque`.
        public float FrontiereEn(byte[] champ, float x, float z) => Distance(Octet(champ, 1, 0, x, z), PORTEE_DES_FRONTIERES_KM);
        public float MarqueEn(byte[] champ, float x, float z) => Distance(Octet(champ, 1, 0, x, z), PORTEE_DE_LA_MARQUE_KM);

        // Mesure dans `champ`, un octet par texel, la distance de chaque texel au bord de la cellule de ce rang servi :
        // un côté entre l'un de ses lieux et un lieu d'une autre cellule ou la mer. Seule sa zone, élargie de la portée, est
        // mesurée ; celle de la cellule marquée d'avant (`avant`, -1 sans elle) revient d'abord au loin. Un rang -1 ne
        // marque rien.
        public void Marque(int rang, int avant, byte[] champ) {
            if (champ == null || champ.Length != Largeur * Hauteur) throw new ArgumentException("un octet par texel");
            var groupes = new int[texels.Length + 1]; double portee = PORTEE_DE_LA_MARQUE_KM / pas;
            if (avant >= 0) Porter(lieux, Largeur, morceaux, champ, 1, 0, groupes, portee, Elargie(zonesDesCellules[avant], portee));
            if (rang < 0) return;
            for (int l = premiers[rang]; l < premiers[rang + 1]; l++) groupes[l + 1] = 1;
            Porter(lieux, Largeur, morceaux, champ, 1, 0, groupes, portee, Elargie(zonesDesCellules[rang], portee));
        }
        private RectInt Elargie(RectInt zone, double portee) {
            int marge = (int)Math.Ceiling(portee) + 1, i0 = Math.Max(0, zone.xMin - marge), j0 = Math.Max(0, zone.yMin - marge);
            return new RectInt(i0, j0, Math.Min(Largeur, zone.xMax + marge) - i0, Math.Min(Hauteur, zone.yMax + marge) - j0);
        }
        private static void Porter(ushort[] lieux, int largeur, Morceau[] morceaux, byte[] champ, int saut, int decalage, int[] groupes, double portee, RectInt zone) =>
            Porter(lieux, largeur, morceaux, champ, saut, decalage, groupes, portee, zone.xMin, zone.yMin, zone.xMax, zone.yMax);
        private byte Octet(byte[] champ, int saut, int decalage, float x, float z) {
            int i = (int)Math.Floor((x - minX) / pas), j = (int)Math.Floor((z - minZ) / pas);
            return i < 0 || j < 0 || i >= Largeur || j >= Hauteur ? AU_LOIN : champ[(j * Largeur + i) * saut + decalage];
        }

        // Mesure dans `champ`, un octet par texel, la distance de chaque texel à la plus proche frontière de son pays :
        // un côté entre deux lieux de pays différents, qu'ils soient d'une même cellule ou de deux. `pays` dit le pays de
        // chaque lieu ; un pays négatif est hors du jeu, comme la mer : il n'a pas de frontière et n'en fait pas. Seuls
        // les texels de la zone, élargie de la portée, sont mesurés de nouveau : c'est assez quand seuls les lieux de la
        // zone ont changé de pays.
        public void Frontieres(IReadOnlyList<int> pays, byte[] champ, RectInt zone) {
            if (pays == null || pays.Count != texels.Length) throw new ArgumentException("un pays par lieu servi");
            if (champ == null || champ.Length != Largeur * Hauteur) throw new ArgumentException("un octet par texel");
            var groupes = new int[texels.Length + 1]; groupes[0] = -1;
            for (int l = 0; l < texels.Length; l++) groupes[l + 1] = pays[l];
            double portee = PORTEE_DES_FRONTIERES_KM / pas; int marge = (int)Math.Ceiling(portee) + 1;
            Porter(lieux, Largeur, morceaux, champ, 1, 0, groupes, portee,
                Math.Max(0, zone.xMin - marge), Math.Max(0, zone.yMin - marge), Math.Min(Largeur, zone.xMax + marge), Math.Min(Hauteur, zone.yMax + marge));
        }

        // L'altitude du sol, en mètres, sous un point en km locaux : 0 en mer.
        public float Altitude(float x, float z) => Relief.Altitude(Origine.X + x * 1000.0, Origine.Y + z * 1000.0);

        // Le pas des grilles pour un rectangle dont le plus grand côté, marge de mer comprise, fait tant de km : un texel
        // par km, sauf si le côté dépasse alors `COTE_MAXIMAL` texels.
        public static double PasPour(double coteKm) => Math.Max(PAS_MINIMAL_KM, coteKm / COTE_MAXIMAL);

        // Le terrain de la carte et de ses formes : chaque cellule servie doit avoir les siennes, au moins un lieu, et
        // chaque lieu un contour. Sans relief donné, la terre est plate.
        public static TerrainDeCarte Lever(CarteLue carte, FormesLues formes, ReliefDeCarte relief = null) {
            if (carte == null) throw new ArgumentNullException(nameof(carte));
            if (formes == null) throw new ArgumentNullException(nameof(formes));
            int n = carte.Cellules.Count;
            if (n == 0) throw new ArgumentException("une carte vide n'a aucun terrain");
            if (formes.Cellules.Count != n) throw new ArgumentException("des formes de " + formes.Cellules.Count + " cellules pour une carte de " + n);
            var lesFormes = new FormeDeCellule[n]; var premiers = new int[n + 1];
            for (int r = 0; r < n; r++) {
                long id = carte.Cellules[r].CellId;
                lesFormes[r] = formes.De(id) ?? throw new ArgumentException("cellule " + id + " : aucune forme servie");
                if (lesFormes[r].Lieux.Count == 0) throw new ArgumentException("cellule " + id + " : aucun lieu");
                premiers[r + 1] = premiers[r] + lesFormes[r].Lieux.Count;
            }
            int nombre = premiers[n];
            if (nombre >= ushort.MaxValue) throw new ArgumentException(nombre + " lieux : trop pour un terrain");
            PointCarte origine = MaillageDeCarte.Centre(carte);
            // Les anneaux en km locaux, x puis z, par lieu puis par polygone ; la boîte de tous leurs points.
            var polygones = new List<List<double[]>>[nombre]; var cellulesDesNumeros = new ushort[nombre + 1]; var rangs = new int[nombre];
            double x0 = double.PositiveInfinity, z0 = double.PositiveInfinity, x1 = double.NegativeInfinity, z1 = double.NegativeInfinity;
            for (int r = 0; r < n; r++)
                for (int k = 0; k < lesFormes[r].Lieux.Count; k++) {
                    FormeDeLieu lieu = lesFormes[r].Lieux[k]; int l = premiers[r] + k, points = 0;
                    polygones[l] = new List<List<double[]>>(); cellulesDesNumeros[l + 1] = (ushort)(r + 1); rangs[l] = (int)lieu.Rang;
                    foreach (PolygoneDeCarte polygone in lieu.Contour) {
                        var anneaux = new List<double[]>();
                        for (int a = -1; a < polygone.Trous.Count; a++) {
                            IReadOnlyList<PointCarte> anneau = a < 0 ? polygone.Exterieur : polygone.Trous[a];
                            var local = new double[anneau.Count * 2];
                            for (int p = 0; p < anneau.Count; p++) {
                                double x = (anneau[p].X - origine.X) / 1000.0, z = (anneau[p].Y - origine.Y) / 1000.0; local[2 * p] = x; local[2 * p + 1] = z;
                                if (x < x0) x0 = x; if (x > x1) x1 = x; if (z < z0) z0 = z; if (z > z1) z1 = z;
                            }
                            anneaux.Add(local); points += anneau.Count;
                        }
                        polygones[l].Add(anneaux);
                    }
                    if (points == 0) throw new ArgumentException("cellule " + carte.Cellules[r].CellId + ", lieu " + lieu.Rang + " : aucun contour");
                }
            var boite = new Bounds(); boite.SetMinMax(new Vector3((float)x0, 0f, (float)z0), new Vector3((float)x1, 0f, (float)z1));
            double minX = x0 - MARGE_DE_MER_KM, minZ = z0 - MARGE_DE_MER_KM, cote = x1 - x0 + 2 * MARGE_DE_MER_KM, haut = z1 - z0 + 2 * MARGE_DE_MER_KM;
            double pas = PasPour(Math.Max(cote, haut));
            int largeur = ParBlocs(cote / pas), hauteur = ParBlocs(haut / pas);

            var lieux = new ushort[largeur * hauteur]; var texels = new int[nombre];
            // Du dernier lieu au premier : un texel que deux lieux recouvrent reste à celui du plus petit numéro.
            for (int l = nombre - 1; l >= 0; l--)
                foreach (List<double[]> polygone in polygones[l]) Remplir(lieux, texels, largeur, hauteur, minX, minZ, pas, polygone, (ushort)(l + 1));
            for (int l = 0; l < nombre; l++)
                if (texels[l] == 0) Garantir(lieux, texels, largeur, hauteur, minX, minZ, pas, polygones[l][0][0], (ushort)(l + 1));
            Combler(lieux, texels, largeur, hauteur, minX, minZ, pas, polygones);

            Enveloppe enveloppe = Envelopper(polygones, out Vector4[] coupes);
            var horsCarte = new byte[2 * (largeur / TEXELS_PAR_LARGE) * (hauteur / TEXELS_PAR_LARGE)];
            var estompe = new byte[(largeur / TEXELS_PAR_LARGE) * (hauteur / TEXELS_PAR_LARGE)];
            byte[] large = Eloigner(lieux, largeur, hauteur, minX, minZ, pas, enveloppe, horsCarte, coupes, estompe);

            Morceau[] morceaux = Separer(lieux, largeur, hauteur, minX, minZ, pas, polygones);
            // Les bords : chaque lieu est son propre groupe. Les côtes : toute la terre est un groupe, la mer l'autre.
            var chacun = new int[nombre + 1]; var terre = new int[nombre + 1];
            for (int v = 1; v <= nombre; v++) { chacun[v] = v; terre[v] = 1; }
            var bords = new byte[2 * largeur * hauteur];
            Porter(lieux, largeur, morceaux, bords, 2, 0, chacun, PORTEE_DES_BORDS_KM / pas, 0, 0, largeur, hauteur);
            Porter(lieux, largeur, morceaux, bords, 2, 1, terre, PORTEE_DES_BORDS_KM / pas, 0, 0, largeur, hauteur);
            // La boîte de chaque lieu en texels, élargie de ce que le comblement ou un texel garanti peut lui ajouter ; celle
            // d'une cellule tient tous ses lieux.
            var zones = new RectInt[nombre]; var zonesDesCellules = new RectInt[n]; int ajout = (int)Math.Ceiling(FENTE_KM / pas) + 3;
            for (int l = 0; l < nombre; l++) {
                double ax = double.PositiveInfinity, az = double.PositiveInfinity, bx = double.NegativeInfinity, bz = double.NegativeInfinity;
                foreach (List<double[]> polygone in polygones[l])
                    for (int k = 0; k + 1 < polygone[0].Length; k += 2) { ax = Math.Min(ax, polygone[0][k]); bx = Math.Max(bx, polygone[0][k]); az = Math.Min(az, polygone[0][k + 1]); bz = Math.Max(bz, polygone[0][k + 1]); }
                int i0 = Math.Max(0, (int)Math.Floor((ax - minX) / pas) - ajout), j0 = Math.Max(0, (int)Math.Floor((az - minZ) / pas) - ajout);
                int i1 = Math.Min(largeur, (int)Math.Ceiling((bx - minX) / pas) + ajout), j1 = Math.Min(hauteur, (int)Math.Ceiling((bz - minZ) / pas) + ajout);
                zones[l] = new RectInt(i0, j0, Math.Max(0, i1 - i0), Math.Max(0, j1 - j0));
            }
            for (int r = 0; r < n; r++) {
                RectInt u = zones[premiers[r]];
                for (int l = premiers[r] + 1; l < premiers[r + 1]; l++) {
                    RectInt v = zones[l]; int ax = Math.Min(u.xMin, v.xMin), az = Math.Min(u.yMin, v.yMin);
                    u = new RectInt(ax, az, Math.Max(u.xMax, v.xMax) - ax, Math.Max(u.yMax, v.yMax) - az);
                }
                zonesDesCellules[r] = u;
            }
            return new TerrainDeCarte(origine, boite, largeur, hauteur, pas, minX, minZ, lieux, texels, large, bords, morceaux, zones, cellulesDesNumeros, premiers, rangs, zonesDesCellules, horsCarte, coupes, estompe, relief ?? ReliefDeCarte.PLAT);
        }

        // L'enveloppe des terres, ses sommets dans le sens trigonométrique (l'arête k va du sommet k au suivant), et si chaque arête est
        // une coupe de la carte. Convexe, sauf là où elle rentre pour suivre une coupe.
        private sealed class Enveloppe {
            public double[] X, Z; public bool[] Coupee, Comblee; // comblée : au-delà de la carte elle aussi, sans terre qui la longe
            public int Nombre => X.Length;
            public double Longueur(int k) { int j = (k + 1) % X.Length; double ux = X[j] - X[k], uz = Z[j] - Z[k]; return Math.Sqrt(ux * ux + uz * uz); }
        }
        // Un côté de lieu ou un trait de la carte, d'un bout à l'autre, et sa longueur, en km.
        private readonly struct Droit {
            public readonly double Ax, Az, Bx, Bz, L;
            public Droit(double ax, double az, double bx, double bz) { Ax = ax; Az = az; Bx = bx; Bz = bz; L = Math.Sqrt((bx - ax) * (bx - ax) + (bz - az) * (bz - az)); }
            // L'écart d'un point à cette droite, à sa gauche positif, et où il se projette : 0 au départ, 1 au bout.
            public double Ecart(double x, double z) => ((Bx - Ax) * (z - Az) - (Bz - Az) * (x - Ax)) / L;
            public double Le(double x, double z) => ((Bx - Ax) * (x - Ax) + (Bz - Az) * (z - Az)) / (L * L);
            // Le même dans le sens de celui-ci, et le cosinus de leur angle.
            public Droit Vers(Droit sens) => (Bx - Ax) * (sens.Bx - sens.Ax) + (Bz - Az) * (sens.Bz - sens.Az) < 0 ? new Droit(Bx, Bz, Ax, Az) : this;
            public double Cosinus(Droit autre) => ((Bx - Ax) * (autre.Bx - autre.Ax) + (Bz - Az) * (autre.Bz - autre.Az)) / (L * autre.L);
        }

        // L'enveloppe des anneaux extérieurs de tous les lieux, et les côtés qui en couvrent les coupes.
        private static Enveloppe Envelopper(List<List<double[]>>[] polygones, out Vector4[] coupes) {
            Enveloppe env = Rentrer(Convexe(polygones), polygones); int n = env.Nombre;
            // Chaque côté extérieur dont les deux bouts sont à moins de l'écart d'une coupe, et entre ses bouts, est de cette coupe.
            var aretes = new List<Droit>(); for (int k = 0; k < n; k++) if (env.Coupee[k]) aretes.Add(new Droit(env.X[k], env.Z[k], env.X[(k + 1) % n], env.Z[(k + 1) % n]));
            var lesCoupes = new List<Vector4>(); foreach (var (_, ax, az, bx, bz, _, _) in Couverts(polygones, aretes)) lesCoupes.Add(new Vector4((float)ax, (float)az, (float)bx, (float)bz));
            // Une suite d'arêtes qu'aucun côté ne couvre, entre deux coupes, plus courte que `COMBLE_MAX_KM`, est au-delà de la carte
            // elle aussi : une terre qui lui manque (le Levant, entre le Sinaï et l'Anatolie), une mer entre deux terres coupées (le golfe de Botnie),
            // ou un creux de la coupe que l'enveloppe enjambe. Sans cela, la mer y rayerait le papier. Une côte, qui court sur des milliers de km, n'en est pas une.
            var coupees = (bool[])env.Coupee.Clone(); env.Comblee = new bool[n];
            for (int k = 0; k < n; k++)
            {
                if (!coupees[k] || coupees[(k + 1) % n]) continue;
                double suite = 0; int j = (k + 1) % n;
                while (!coupees[j] && j != k) { suite += env.Longueur(j); j = (j + 1) % n; }
                if (j == k || suite > COMBLE_MAX_KM) continue;
                for (int m = (k + 1) % n; m != j; m = (m + 1) % n) env.Coupee[m] = env.Comblee[m] = true;
            }
            coupes = lesCoupes.ToArray(); return env;
        }
        private static IEnumerable<(double ax, double az, double bx, double bz)> Cotes(List<List<double[]>>[] polygones) {
            foreach (List<List<double[]>> lieu in polygones) foreach (List<double[]> polygone in lieu) { double[] a = polygone[0]; for (int c = 0; c + 3 < a.Length; c += 2) yield return (a[c], a[c + 1], a[c + 2], a[c + 3]); }
        }
        // Les côtés extérieurs posés sur l'une de ces arêtes, dans l'ordre des lieux : la première qui convient, le côté, et de où à où il la couvre.
        private static IEnumerable<(int arete, double ax, double az, double bx, double bz, double debut, double fin)> Couverts(List<List<double[]>>[] polygones, List<Droit> desAretes) {
            Droit[] aretes = desAretes.ToArray(); if (aretes.Length == 0) return Array.Empty<(int, double, double, double, double, double, double)>(); var parLieu = new List<(int, double, double, double, double, double, double)>[polygones.Length];
            Parallel.For(0, polygones.Length, l => {
                foreach (List<double[]> polygone in polygones[l]) {
                    double[] p = polygone[0]; for (int c = 0; c + 3 < p.Length; c += 2) for (int k = 0; k < aretes.Length; k++)
                        if (Couvre(aretes[k], p[c], p[c + 1], p[c + 2], p[c + 3], out double debut, out double fin)) { (parLieu[l] ??= new List<(int, double, double, double, double, double, double)>()).Add((k, p[c], p[c + 1], p[c + 2], p[c + 3], debut, fin)); break; }
                }
            });
            return parLieu.Where(l => l != null).SelectMany(l => l);
        }
        // Un côté est-il posé sur cette arête, et de où à où, de 0 à son départ à 1 à son bout.
        private static bool Couvre(in Droit a, double ax, double az, double bx, double bz, out double debut, out double fin) {
            debut = fin = 0; if (Math.Abs(a.Ecart(ax, az)) > ECART_DE_COUPE_KM || Math.Abs(a.Ecart(bx, bz)) > ECART_DE_COUPE_KM) return false;
            double t0 = a.Le(ax, az), t1 = a.Le(bx, bz); debut = Math.Min(t0, t1); fin = Math.Max(t0, t1); return debut >= -0.01 && fin <= 1.01;
        }
        // L'enveloppe convexe, et celles de ses arêtes que des côtés couvrent assez pour être des coupes.
        private static Enveloppe Convexe(List<List<double[]>>[] polygones) {
            int nombre = 0; foreach (List<List<double[]>> lieu in polygones) foreach (List<double[]> polygone in lieu) nombre += polygone[0].Length / 2;
            var xs = new double[nombre]; var zs = new double[nombre]; int pris = 0;
            foreach (List<List<double[]>> lieu in polygones)
                foreach (List<double[]> polygone in lieu)
                    for (int k = 0; k + 1 < polygone[0].Length; k += 2) { xs[pris] = polygone[0][k]; zs[pris++] = polygone[0][k + 1]; }
            // D'ouest en est, puis du sud au nord ceux d'un même méridien. Des centaines de milliers de couples se trieraient dix fois plus lentement que ces nombres.
            Array.Sort(xs, zs); for (int k = 0, s; k < nombre; k = s) { for (s = k + 1; s < nombre && xs[s] == xs[k]; s++) { } if (s - k > 1) Array.Sort(zs, k, s - k); }
            double Croix((double x, double z) o, (double x, double z) a, (double x, double z) b) => (a.x - o.x) * (b.z - o.z) - (a.z - o.z) * (b.x - o.x);
            var bas = new List<(double x, double z)>(); var haut = new List<(double x, double z)>();
            for (int i = 0; i < nombre; i++) { var q = (x: xs[i], z: zs[i]); while (bas.Count >= 2 && Croix(bas[bas.Count - 2], bas[bas.Count - 1], q) <= 0) bas.RemoveAt(bas.Count - 1); bas.Add(q); }
            for (int i = nombre - 1; i >= 0; i--) { var q = (x: xs[i], z: zs[i]); while (haut.Count >= 2 && Croix(haut[haut.Count - 2], haut[haut.Count - 1], q) <= 0) haut.RemoveAt(haut.Count - 1); haut.Add(q); }
            bas.RemoveAt(bas.Count - 1); haut.RemoveAt(haut.Count - 1); bas.AddRange(haut);
            int n = bas.Count; var env = new Enveloppe { X = new double[n], Z = new double[n], Coupee = new bool[n] };
            for (int k = 0; k < n; k++) { env.X[k] = bas[k].x; env.Z[k] = bas[k].z; }
            var longues = new List<int>(); var couvertes = new List<(double debut, double fin)>[n]; for (int k = 0; k < n; k++) if (env.Longueur(k) >= ARETE_MIN_KM) longues.Add(k);
            foreach (var (a, _, _, _, _, debut, fin) in Couverts(polygones, longues.ConvertAll(k => new Droit(env.X[k], env.Z[k], env.X[(k + 1) % n], env.Z[(k + 1) % n])))) (couvertes[longues[a]] ??= new List<(double, double)>()).Add((debut, fin));
            for (int k = 0; k < n; k++) {
                if (couvertes[k] == null) continue;
                couvertes[k].Sort(); double couvert = 0, jusque = double.NegativeInfinity;
                foreach (var (debut, fin) in couvertes[k]) { double de = Math.Max(debut, jusque); if (fin > de) { couvert += fin - de; jusque = fin; } }
                env.Coupee[k] = couvert >= COUVERTURE_MIN;
            }
            return env;
        }
        // La même, rentrée sous chacune de ses longues arêtes que rien ne couvre pour suivre les traits où la carte est taillée en deçà d'elle.
        private static Enveloppe Rentrer(Enveloppe convexe, List<List<double[]>>[] polygones) {
            int n = convexe.Nombre; var libres = new List<int>(); for (int k = 0; k < n; k++) if (!convexe.Coupee[k] && convexe.Longueur(k) >= TAILLE_MIN_KM) libres.Add(k);
            if (libres.Count == 0) return convexe;
            var droits = new List<Droit>(); foreach (var (ax, az, bx, bz) in Cotes(polygones)) if (Math.Abs(bx - ax) + Math.Abs(bz - az) >= COTE_DROIT_KM) { var c = new Droit(ax, az, bx, bz); if (c.L >= COTE_DROIT_KM) droits.Add(c); }
            List<Droit> traits = Traits(droits); if (traits.Count == 0) return convexe;
            var x = new List<double>(); var z = new List<double>(); var coupee = new List<bool>();
            void Aller(double versX, double versZ, bool parUneCoupe) { if (x.Count > 0) { double dx = versX - x[x.Count - 1], dz = versZ - z[z.Count - 1]; if (dx * dx + dz * dz < 1e-6) return; coupee.Add(parUneCoupe); } x.Add(versX); z.Add(versZ); }
            for (int k = 0; k < n; k++) {
                int suivant = (k + 1) % n; var arete = new Droit(convexe.X[k], convexe.Z[k], convexe.X[suivant], convexe.Z[suivant]); Aller(convexe.X[k], convexe.Z[k], x.Count > 0 && convexe.Coupee[(k + n - 1) % n]);
                if (!libres.Contains(k)) continue; Droit? avant = null;
                foreach (Droit t in Suite(traits, arete, POCHE_KM, 0.9)) {
                    // Entre deux traits, les longs côtés droits qui courent d'un bout à l'autre du vide.
                    if (avant is Droit a) { var vide = new Droit(a.Bx, a.Bz, t.Ax, t.Az); if (vide.L > 0 && vide.L <= COMBLE_MAX_KM) foreach (Droit c in Suite(droits.FindAll(c => c.L >= COTE_DU_COMBLE_KM), vide, ECART_DU_COMBLE_KM, 0.99)) { Aller(c.Ax, c.Az, false); Aller(c.Bx, c.Bz, true); } }
                    Aller(t.Ax, t.Az, false); Aller(t.Bx, t.Bz, true); avant = t;
                }
            }
            coupee.Add(convexe.Coupee[n - 1]); return new Enveloppe { X = x.ToArray(), Z = z.ToArray(), Coupee = coupee.ToArray() };
        }
        // Ceux de ces droits qui longent cette arête sans se doubler, dans son sens et dans l'ordre où on les rencontre : à `ecart` km d'elle au plus, et presque parallèles.
        private static List<Droit> Suite(List<Droit> droits, Droit arete, double ecart, double cosinus) {
            var ici = new List<(double debut, double fin, Droit d)>();
            foreach (Droit brut in droits) {
                Droit d = brut.Vers(arete); if (d.Cosinus(arete) < cosinus || Math.Abs(arete.Ecart(d.Ax, d.Az)) > ecart || Math.Abs(arete.Ecart(d.Bx, d.Bz)) > ecart) continue;
                double debut = arete.Le(d.Ax, d.Az), fin = arete.Le(d.Bx, d.Bz); if (debut >= -1e-6 && fin <= 1 + 1e-6) ici.Add((debut, fin, d));
            }
            ici.Sort((a, b) => a.debut.CompareTo(b.debut)); var suite = new List<Droit>(); double jusque = -1e-3; foreach (var (debut, fin, d) in ici) if (debut >= jusque - 1e-6) { suite.Add(d); jusque = fin; }
            return suite;
        }
        // Les traits où la carte est taillée : du plus long côté au plus court, tous ceux qui sont posés sur sa droite.
        private static List<Droit> Traits(List<Droit> droits) {
            var ordre = new List<Droit>(droits); ordre.Sort((a, b) => b.L.CompareTo(a.L)); var pris = new bool[ordre.Count]; var traits = new List<Droit>();
            for (int k = 0; k < ordre.Count && ordre[k].L >= COTE_REPERE_KM; k++) {
                if (pris[k]) continue; Droit d = ordre[k]; double debut = 0, fin = 1, somme = d.L; int combien = 1; var siens = new List<int>();
                for (int m = 0; m < ordre.Count; m++) {
                    if (m == k || pris[m]) continue; Droit c = ordre[m]; double t0 = d.Le(c.Ax, c.Az), t1 = d.Le(c.Bx, c.Bz);
                    // La direction du premier côté n'est connue qu'à l'arrondi du service près : l'écart permis grandit avec la distance.
                    double permis = ALIGNE_KM + 0.0015 * Math.Max(Math.Abs(t0), Math.Abs(t1)); if (Math.Abs(d.Ecart(c.Ax, c.Az)) > permis || Math.Abs(d.Ecart(c.Bx, c.Bz)) > permis) continue;
                    siens.Add(m); somme += c.L; combien++; debut = Math.Min(debut, Math.Min(t0, t1)); fin = Math.Max(fin, Math.Max(t0, t1));
                }
                if (combien < COTES_ALIGNES || somme < TAILLE_MIN_KM || somme < COUVERTURE_MIN * (fin - debut) * d.L) continue;
                foreach (int m in siens) pris[m] = true; double ux = d.Bx - d.Ax, uz = d.Bz - d.Az; traits.Add(new Droit(d.Ax + debut * ux, d.Az + debut * uz, d.Ax + fin * ux, d.Az + fin * uz));
            }
            return traits;
        }

        // Pour chaque texel de mer hors de l'enveloppe, l'arête la plus proche : si c'est une coupe, la mer y est hors
        // de la carte, et sa proximité à la coupe s'écrit, de 255 sur elle à 0 à la marge de mer. Rend, pour chaque texel, ce que le papier y prend de la mer, de 0 à 1 :
        // tout loin du bout d'une coupe, de moins en moins vers la mer libre. L'estompe y est entière au-delà d'une terre coupée ; au-delà d'une mer, elle monte avec le fondu.
        private static float[] HorsDeLaCarte(bool[] terre, int l, int h, double minX, double minZ, double pas, Enveloppe env, byte[] sortie, byte[] estompe) {
            var hors = new float[l * h]; int n = env.X.Length; if (Array.IndexOf(env.Coupee, true) < 0) return hors;
            Parallel.For(0, h, j => {
                double z = minZ + (j + 0.5) * pas;
                for (int i = 0; i < l; i++) {
                    int k = j * l + i; if (terre[k]) continue;
                    double x = minX + (i + 0.5) * pas, coupe = double.PositiveInfinity, libre = double.PositiveInfinity, comblee = double.PositiveInfinity, aTerre = double.PositiveInfinity; bool dehors = true;
                    for (int e = 0; e < n; e++) {
                        double ax = env.X[e], az = env.Z[e], bx = env.X[(e + 1) % n], bz = env.Z[(e + 1) % n], ux = bx - ax, uz = bz - az, l2 = ux * ux + uz * uz;
                        if ((az > z) != (bz > z) && x < ax + (z - az) / uz * ux) dehors = !dehors; // une arête de plus à l'est : de l'autre côté de l'enveloppe
                        double t = l2 > 0 ? Math.Min(Math.Max(((x - ax) * ux + (z - az) * uz) / l2, 0), 1) : 0, dx = x - ax - t * ux, dz = z - az - t * uz, d = dx * dx + dz * dz;
                        if (!env.Coupee[e]) { if (d < libre) libre = d; continue; }
                        if (d < coupe) coupe = d; if (env.Comblee[e]) { if (d < comblee) comblee = d; } else if (d < aTerre) aTerre = d;
                    }
                    coupe = Math.Sqrt(coupe); libre = Math.Sqrt(libre); double fondu = Math.Min(coupe / FONDU_DU_PAPIER_KM, 1);
                    if (!dehors) { if (coupe <= libre && fondu < 1) { sortie[2 * k] = (byte)((SUR_LA_COUPE - 1) * (1 - fondu)); sortie[2 * k + 1] = 255; } continue; }
                    double part = Math.Min(Math.Max(0.5 + (libre - coupe) / FONDU_AU_LARGE_KM, 0), 1); if (part <= 0) continue;
                    hors[k] = (float)part; double pris = part * (SUR_LA_COUPE + (255 - SUR_LA_COUPE) * fondu), entiere = Math.Min(Math.Max(0.5 + (Math.Sqrt(comblee) - Math.Sqrt(aTerre)) / FONDU_DU_PAPIER_KM, 0), 1);
                    sortie[2 * k] = (byte)pris; estompe[k] = (byte)(pris + (255 * part - pris) * entiere);
                    sortie[2 * k + 1] = (byte)Math.Round(255 * (1 - Math.Min(coupe, MARGE_DE_MER_KM) / MARGE_DE_MER_KM));
                }
            });
            return hors;
        }
        // Le nombre de texels d'un côté : assez pour le couvrir, par blocs de huit.
        private const int BLOC = 8;
        private static int ParBlocs(double texels) => Math.Max(2, (int)Math.Ceiling(texels / BLOC)) * BLOC;

        private static void Prendre(ushort[] lieux, int[] texels, int index, ushort valeur) {
            ushort avant = lieux[index]; if (avant == valeur) return;
            if (avant != 0) texels[avant - 1]--;
            lieux[index] = valeur; texels[valeur - 1]++;
        }

        // Ligne de texels par ligne : les centres pris entre deux croisements du bord, l'ouest compris, l'est exclu, pour
        // que deux lieux voisins ne prennent jamais le même texel.
        private static void Remplir(ushort[] lieux, int[] texels, int largeur, int hauteur, double minX, double minZ, double pas, List<double[]> polygone, ushort valeur) {
            double bas = double.PositiveInfinity, haut = double.NegativeInfinity;
            foreach (double[] anneau in polygone) for (int k = 1; k < anneau.Length; k += 2) { if (anneau[k] < bas) bas = anneau[k]; if (anneau[k] > haut) haut = anneau[k]; }
            int j0 = Math.Max(0, (int)Math.Ceiling((bas - minZ) / pas - 0.5)), j1 = Math.Min(hauteur - 1, (int)Math.Floor((haut - minZ) / pas - 0.5));
            var croisements = new List<double>();
            for (int j = j0; j <= j1; j++) {
                double z = minZ + (j + 0.5) * pas; croisements.Clear();
                foreach (double[] a in polygone)
                    for (int k = 0; k + 3 < a.Length; k += 2)
                        if ((a[k + 1] > z) != (a[k + 3] > z)) croisements.Add(a[k] + (z - a[k + 1]) / (a[k + 3] - a[k + 1]) * (a[k + 2] - a[k]));
                croisements.Sort();
                for (int c = 0; c + 1 < croisements.Count; c += 2) {
                    int i0 = Math.Max(0, (int)Math.Ceiling((croisements[c] - minX) / pas - 0.5)), i1 = Math.Min(largeur, (int)Math.Ceiling((croisements[c + 1] - minX) / pas - 0.5));
                    for (int i = i0; i < i1; i++) Prendre(lieux, texels, j * largeur + i, valeur);
                }
            }
        }

        // Un lieu qu'aucun centre de texel ne touche prend le texel de son premier anneau, ou le plus proche qui soit
        // à la mer ou à un lieu qui en garde un autre. Faute d'un tel texel, il reste sans texel, et cela se compte.
        private static void Garantir(ushort[] lieux, int[] texels, int largeur, int hauteur, double minX, double minZ, double pas, double[] anneau, ushort valeur) {
            double x = 0, z = 0; int points = anneau.Length / 2;
            for (int k = 0; k < points; k++) { x += anneau[2 * k]; z += anneau[2 * k + 1]; }
            int ci = Math.Min(Math.Max((int)Math.Floor((x / points - minX) / pas), 0), largeur - 1), cj = Math.Min(Math.Max((int)Math.Floor((z / points - minZ) / pas), 0), hauteur - 1);
            for (int rayon = 0; rayon <= 2; rayon++)
                for (int dj = -rayon; dj <= rayon; dj++)
                    for (int di = -rayon; di <= rayon; di++) {
                        if (Math.Max(Math.Abs(di), Math.Abs(dj)) != rayon) continue;
                        int i = ci + di, j = cj + dj; if (i < 0 || j < 0 || i >= largeur || j >= hauteur) continue;
                        ushort avant = lieux[j * largeur + i];
                        if (avant != 0 && texels[avant - 1] < 2) continue;
                        Prendre(lieux, texels, j * largeur + i, valeur); return;
                    }
        }

        // Un texel de mer pris entre deux lieux, à moins de FENTE_KM de chacun et l'un en face de l'autre, est dans
        // une fente entre deux tracés du même bord : il va à celui du plus grand numéro, et la grille suit ainsi le tracé
        // de l'autre. Un détroit plus étroit que deux fois FENTE_KM entre deux lieux se ferme donc au dessin.
        private static void Combler(ushort[] lieux, int[] texels, int largeur, int hauteur, double minX, double minZ, double pas, List<List<double[]>>[] polygones) {
            double portee = FENTE_KM / pas; var proches = new Dictionary<int, Proches>();
            for (int r = 0; r < polygones.Length; r++)
                foreach (List<double[]> polygone in polygones[r])
                    foreach (double[] a in polygone)
                        for (int k = 0; k + 3 < a.Length; k += 2) {
                            double ax = (a[k] - minX) / pas, az = (a[k + 1] - minZ) / pas, dx = (a[k + 2] - minX) / pas - ax, dz = (a[k + 3] - minZ) / pas - az;
                            double l2 = dx * dx + dz * dz, inv = l2 > 0 ? 1 / l2 : 0;
                            int i0 = Math.Max(0, (int)Math.Ceiling(Math.Min(ax, ax + dx) - portee - 0.5)), i1 = Math.Min(largeur - 1, (int)Math.Floor(Math.Max(ax, ax + dx) + portee - 0.5));
                            int j0 = Math.Max(0, (int)Math.Ceiling(Math.Min(az, az + dz) - portee - 0.5)), j1 = Math.Min(hauteur - 1, (int)Math.Floor(Math.Max(az, az + dz) + portee - 0.5));
                            for (int j = j0; j <= j1; j++)
                                for (int i = i0; i <= i1; i++) {
                                    int index = j * largeur + i; if (lieux[index] != 0) continue;
                                    double px = i + 0.5 - ax, pz = j + 0.5 - az, t = Math.Min(Math.Max((px * dx + pz * dz) * inv, 0), 1);
                                    double x = t * dx - px, z = t * dz - pz, d = Math.Sqrt(x * x + z * z); if (d >= portee) continue;
                                    if (!proches.TryGetValue(index, out Proches p)) p = new Proches { R1 = -1, R2 = -1 };
                                    if (p.R1 == r) { if (d < p.D1) { p.D1 = d; p.X1 = x; p.Z1 = z; } }
                                    else if (p.R1 < 0 || d < p.D1) { p.R2 = p.R1; p.D2 = p.D1; p.X2 = p.X1; p.Z2 = p.Z1; p.R1 = r; p.D1 = d; p.X1 = x; p.Z1 = z; }
                                    else if (p.R2 == r) { if (d < p.D2) { p.D2 = d; p.X2 = x; p.Z2 = z; } }
                                    else if (p.R2 < 0 || d < p.D2) { p.R2 = r; p.D2 = d; p.X2 = x; p.Z2 = z; }
                                    proches[index] = p;
                                }
                        }
            foreach (KeyValuePair<int, Proches> paire in proches) {
                Proches p = paire.Value;
                if (p.R2 >= 0 && p.X1 * p.X2 + p.Z1 * p.Z2 <= 0) Prendre(lieux, texels, paire.Key, (ushort)(Math.Max(p.R1, p.R2) + 1));
            }
        }

        // Les côtés servis qui séparent vraiment deux lieux sur la grille, coupés en bouts d'un texel au plus, chacun
        // jugé en son milieu : la grille doit dire son lieu juste en dedans, et un autre, ou la mer, juste en dehors.
        // Le texel du milieu lui-même est lu, du dedans comme du dehors : d'une pointe de terre ou d'une entaille de mer
        // plus fine qu'un texel, la grille ne garde que des texels épars, que les sondes d'à côté enjambent.
        // Un côté qui longe l'intérieur d'un lieu (un tracé recouvert, le bord d'une fente comblée) ne sépare rien.
        // Entre deux lieux, seul le côté de celui du plus petit numéro est gardé : un bord n'a qu'un tracé. Les bouts
        // qui se suivent sur un même côté, face au même voisin, font un seul morceau.
        private static Morceau[] Separer(ushort[] lieux, int largeur, int hauteur, double minX, double minZ, double pas, List<List<double[]>>[] polygones) {
            var morceaux = new List<Morceau>();
            int Lue(double x, double z) {
                int i = (int)Math.Floor(x), j = (int)Math.Floor(z);
                return i < 0 || j < 0 || i >= largeur || j >= hauteur ? 0 : lieux[j * largeur + i];
            }
            for (int r = 0; r < polygones.Length; r++) {
                int soi = r + 1;
                foreach (List<double[]> polygone in polygones[r])
                    for (int a = 0; a < polygone.Count; a++) {
                        double[] anneau = polygone[a]; double aire = 0;
                        for (int k = 0; k + 3 < anneau.Length; k += 2) aire += anneau[k] * anneau[k + 3] - anneau[k + 2] * anneau[k + 1];
                        // Un anneau extérieur qui tourne à gauche, ou un trou qui tourne à droite, a le dehors du lieu à sa droite.
                        double sens = (aire > 0) == (a == 0) ? 1 : -1;
                        for (int k = 0; k + 3 < anneau.Length; k += 2) {
                            double ax = (anneau[k] - minX) / pas, az = (anneau[k + 1] - minZ) / pas, dx = (anneau[k + 2] - minX) / pas - ax, dz = (anneau[k + 3] - minZ) / pas - az;
                            double l = Math.Sqrt(dx * dx + dz * dz); if (l <= 0) continue;
                            double nx = sens * dz / l, nz = -sens * dx / l; // vers le dehors, long d'un texel
                            int bouts = Math.Max(1, (int)Math.Ceiling(l)), debut = 0, voisine = -1; // -1 : rien n'est séparé
                            for (int b = 0; b <= bouts; b++) {
                                int vue = -1;
                                if (b < bouts) {
                                    double mx = ax + (b + 0.5) / bouts * dx, mz = az + (b + 0.5) / bouts * dz;
                                    int dehors = Lue(mx, mz);
                                    if (dehors == soi || Lue(mx - 0.75 * nx, mz - 0.75 * nz) == soi || Lue(mx - 1.25 * nx, mz - 1.25 * nz) == soi) {
                                        if (dehors == soi) dehors = Lue(mx + 0.75 * nx, mz + 0.75 * nz);
                                        if (dehors == soi) dehors = Lue(mx + 1.5 * nx, mz + 1.5 * nz);
                                        if (dehors == soi) dehors = Lue(mx + 2.5 * nx, mz + 2.5 * nz);
                                        if (dehors == 0 || dehors > soi) vue = dehors;
                                    }
                                }
                                if (vue == voisine) continue;
                                if (voisine >= 0) morceaux.Add(new Morceau { Dedans = (ushort)soi, Dehors = (ushort)voisine,
                                    Ax = (float)(ax + dx * debut / bouts), Az = (float)(az + dz * debut / bouts), Bx = (float)(ax + dx * b / bouts), Bz = (float)(az + dz * b / bouts) });
                                voisine = vue; debut = b;
                            }
                        }
                    }
            }
            return morceaux.ToArray();
        }

        // Écrit dans un canal de `champ` (un octet tous les `saut`, à partir de `decalage`), pour chaque texel du
        // rectangle [i0, i1[ × [j0, j1[, la distance de son centre au plus proche morceau qui sépare son groupe d'un
        // autre, ou `AU_LOIN` à `portee` texels et plus. `groupes` range chaque numéro de texel dans un groupe ; un
        // groupe négatif n'a pas de bord et n'en fait pas. Chaque bande de lignes est à une seule tâche, qui y passe
        // tous les morceaux à sa portée : le résultat ne dépend pas de l'ordre des tâches.
        private static void Porter(ushort[] lieux, int largeur, Morceau[] morceaux, byte[] champ, int saut, int decalage, int[] groupes, double portee, int i0, int j0, int i1, int j1) {
            if (i1 <= i0 || j1 <= j0) return;
            var parBande = new List<int>[(j1 - j0 + BANDE - 1) / BANDE];
            for (int m = 0; m < morceaux.Length; m++) {
                Morceau c = morceaux[m]; int g1 = groupes[c.Dedans], g2 = groupes[c.Dehors];
                if (g1 == g2 || g1 < 0 || g2 < 0 || Math.Max(c.Ax, c.Bx) + portee < i0 || Math.Min(c.Ax, c.Bx) - portee > i1) continue;
                int bas = Math.Max(j0, (int)Math.Floor(Math.Min(c.Az, c.Bz) - portee - 0.5)), haut = Math.Min(j1 - 1, (int)Math.Ceiling(Math.Max(c.Az, c.Bz) + portee - 0.5));
                for (int b = (bas - j0) / BANDE; bas <= haut && b <= (haut - j0) / BANDE; b++) (parBande[b] ?? (parBande[b] = new List<int>())).Add(m);
            }
            double portee2 = portee * portee;
            Parallel.For(0, parBande.Length, b => {
                int debut = j0 + b * BANDE, fin = Math.Min(debut + BANDE, j1);
                for (int j = debut; j < fin; j++)
                    for (int i = i0; i < i1; i++) champ[(j * largeur + i) * saut + decalage] = AU_LOIN;
                if (parBande[b] == null) return;
                foreach (int m in parBande[b]) {
                    Morceau c = morceaux[m]; int g1 = groupes[c.Dedans], g2 = groupes[c.Dehors];
                    double dx = c.Bx - c.Ax, dz = c.Bz - c.Az, l2 = dx * dx + dz * dz, inv = l2 > 0 ? 1 / l2 : 0;
                    int ia = Math.Max(i0, (int)Math.Ceiling(Math.Min(c.Ax, c.Bx) - portee - 0.5)), ib = Math.Min(i1 - 1, (int)Math.Floor(Math.Max(c.Ax, c.Bx) + portee - 0.5));
                    int ja = Math.Max(debut, (int)Math.Ceiling(Math.Min(c.Az, c.Bz) - portee - 0.5)), jb = Math.Min(fin - 1, (int)Math.Floor(Math.Max(c.Az, c.Bz) + portee - 0.5));
                    for (int j = ja; j <= jb; j++) {
                        double pz = j + 0.5 - c.Az; int ligne = j * largeur;
                        for (int i = ia; i <= ib; i++) {
                            int g = groupes[lieux[ligne + i]]; if (g != g1 && g != g2) continue;
                            double px = i + 0.5 - c.Ax, t = Math.Min(Math.Max((px * dx + pz * dz) * inv, 0), 1);
                            double ex = px - t * dx, ez = pz - t * dz, d2 = ex * ex + ez * ez; if (d2 >= portee2) continue;
                            byte code = (byte)(255 * Math.Sqrt(Math.Sqrt(d2) / portee) + 0.5); int k = (ligne + i) * saut + decalage;
                            if (code < champ[k]) champ[k] = code;
                        }
                    }
                }
            });
        }

        // Combien chaque texel du large est loin de toute terre, de 0 au rivage à 255 au grand large. La mer hors de la carte n'est pas une
        // mer : elle reste à 0, et le papier la couvre. L'estompe s'écrit avec lui, sur la même grille : elle suit la terre et la mer hors
        // de la carte telles qu'il les voit.
        private static byte[] Eloigner(ushort[] lieux, int largeur, int hauteur, double minX, double minZ, double pasDesLieux, Enveloppe enveloppe, byte[] horsCarte, Vector4[] coupes, byte[] estompe) {
            int l = largeur / TEXELS_PAR_LARGE, h = hauteur / TEXELS_PAR_LARGE; double pas = pasDesLieux * TEXELS_PAR_LARGE;
            var terre = new bool[l * h]; // la moitié de ses texels de lieux, au moins
            Parallel.For(0, h, j => {
                for (int i = 0; i < l; i++) {
                    int aTerre = 0;
                    for (int dj = 0; dj < TEXELS_PAR_LARGE; dj++) for (int di = 0; di < TEXELS_PAR_LARGE; di++) if (lieux[(j * TEXELS_PAR_LARGE + dj) * largeur + i * TEXELS_PAR_LARGE + di] != 0) aTerre++;
                    terre[j * l + i] = aTerre * 2 >= TEXELS_PAR_LARGE * TEXELS_PAR_LARGE;
                }
            });
            float[] hors = HorsDeLaCarte(terre, l, h, minX, minZ, pas, enveloppe, horsCarte, estompe);
            Estomper(terre, hors, l, h, minX, minZ, pas, coupes, estompe);
            // En deçà de la coupe, ce que l'estompe touche se dit sur la coupe : le papier, lu entre deux texels, ne fonce
            // pas vers la mer du large contre la terre qu'il prolonge.
            for (int k = 0; k < estompe.Length; k++) if (hors[k] <= 0f && estompe[k] > 0) horsCarte[2 * k + 1] = 255;
            float[] versLaTerre = Distances(terre, l, h, (float)pas); var loin = new float[l * h];
            // Lissé, pour que les lignes où deux rivages sont aussi loin ne se voient pas.
            Parallel.For(0, h, j => { for (int i = 0; i < l; i++) { int k = j * l + i; if (!terre[k]) loin[k] = (1f - hors[k]) * (float)Plonge(versLaTerre[k] / LARGE_KM); } });
            Flouter(loin, l, h, Math.Max(1, (int)Math.Round(FLOU_DE_MER_KM / pas)));
            var octets = new byte[l * h]; for (int k = 0; k < octets.Length; k++) octets[k] = terre[k] || hors[k] >= 1f ? (byte)0 : (byte)(255 * loin[k] + 0.5f);
            return octets;
        }

        // À terre, la proximité de chaque texel au plus proche côté qui coupe la carte, de 255 sur lui à 0 à la portée de
        // l'estompe ; la mer hors de la carte vaut déjà 255 contre elle, pour que la terre et le papier se rejoignent sans marche entre deux
        // texels. Un texel de mer à moins de deux pas d'un tel côté, en deçà de l'enveloppe, est à cheval sur lui (moins
        // de la moitié de ses texels à terre) : il prend sa proximité aussi, sinon il tirerait un pointillé de mer le long
        // de la coupe. Toute autre mer vaut 0. Seules les lignes que la portée d'un côté atteint sont lues pour lui.
        private static void Estomper(bool[] terre, float[] hors, int l, int h, double minX, double minZ, double pas, Vector4[] coupes, byte[] estompe) {
            if (coupes.Length == 0) return;
            double portee = PORTEE_DE_L_ESTOMPE_KM;
            Parallel.For(0, h, j => {
                double z = minZ + (j + 0.5) * pas;
                foreach (Vector4 c in coupes) {
                    if (z < Math.Min(c.y, c.w) - portee || z > Math.Max(c.y, c.w) + portee) continue;
                    int i0 = Math.Max(0, (int)Math.Floor((Math.Min(c.x, c.z) - portee - minX) / pas)), i1 = Math.Min(l - 1, (int)Math.Ceiling((Math.Max(c.x, c.z) + portee - minX) / pas));
                    double ux = c.z - c.x, uz = c.w - c.y, l2 = ux * ux + uz * uz;
                    for (int i = i0; i <= i1; i++) {
                        int k = j * l + i; if (hors[k] > 0f) continue;
                        double x = minX + (i + 0.5) * pas, t = l2 > 0 ? Math.Min(Math.Max(((x - c.x) * ux + (z - c.y) * uz) / l2, 0), 1) : 0;
                        double dx = x - c.x - t * ux, dz = z - c.y - t * uz, d = Math.Sqrt(dx * dx + dz * dz);
                        if (d >= (terre[k] ? portee : 2 * pas)) continue;
                        byte proche = (byte)Math.Round(255 * (1 - d / portee));
                        if (proche > estompe[k]) estompe[k] = proche;
                    }
                }
            });
        }

        // De 0 à 1, d'abord vite puis de plus en plus doucement, 1 après.
        private static double Plonge(double t) { t = 1 - Math.Min(Math.Max(t, 0), 1); return 1 - t * t * t; }

        // Deux passes de moyenne glissante par axe ; au bord, la moyenne ne compte que ce qui existe.
        private static void Flouter(float[] valeurs, int l, int h, int rayon) {
            var tampon = new float[valeurs.Length];
            for (int passe = 0; passe < 2; passe++) {
                Parallel.For(0, h, j => { Glisser(valeurs, tampon, j * l, 1, l, rayon); });
                Parallel.For(0, l, i => { Glisser(tampon, valeurs, i, l, h, rayon); });
            }
        }
        private static void Glisser(float[] source, float[] cible, int debut, int saut, int nombre, int rayon) {
            double somme = 0; int compte = 0;
            for (int k = 0; k < Math.Min(rayon, nombre); k++) { somme += source[debut + k * saut]; compte++; }
            for (int k = 0; k < nombre; k++) {
                if (k + rayon < nombre) { somme += source[debut + (k + rayon) * saut]; compte++; }
                if (k - rayon - 1 >= 0) { somme -= source[debut + (k - rayon - 1) * saut]; compte--; }
                cible[debut + k * saut] = (float)(somme / compte);
            }
        }

        // La distance en km de chaque texel au plus proche texel marqué, par deux balayages (droit 1, diagonale √2).
        private static float[] Distances(bool[] marques, int l, int h, float pas) {
            const float LOIN = 1e9f; float droit = pas, biais = pas * 1.41421356f;
            var d = new float[marques.Length];
            for (int k = 0; k < d.Length; k++) d[k] = marques[k] ? 0f : LOIN;
            for (int j = 0; j < h; j++)
                for (int i = 0; i < l; i++) {
                    int k = j * l + i; float m = d[k]; if (m == 0f) continue;
                    if (i > 0) m = Math.Min(m, d[k - 1] + droit);
                    if (j > 0) { m = Math.Min(m, d[k - l] + droit); if (i > 0) m = Math.Min(m, d[k - l - 1] + biais); if (i + 1 < l) m = Math.Min(m, d[k - l + 1] + biais); }
                    d[k] = m;
                }
            for (int j = h - 1; j >= 0; j--)
                for (int i = l - 1; i >= 0; i--) {
                    int k = j * l + i; float m = d[k]; if (m == 0f) continue;
                    if (i + 1 < l) m = Math.Min(m, d[k + 1] + droit);
                    if (j + 1 < h) { m = Math.Min(m, d[k + l] + droit); if (i + 1 < l) m = Math.Min(m, d[k + l + 1] + biais); if (i > 0) m = Math.Min(m, d[k + l - 1] + biais); }
                    d[k] = m;
                }
            return d;
        }
    }
}
