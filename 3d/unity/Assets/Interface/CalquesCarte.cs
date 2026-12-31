using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Interface
{
    // L'échelle dessinée d'une légende : des teintes fondues de l'une à l'autre (`Degrade`) ou trois pastilles, et trois étiquettes, de gauche à droite ;
    // ou des paliers (`Paliers`) : une pastille par palier, et sous chaque limite entre deux pastilles la borne qui les sépare, un nombre seul, dont la
    // légende dit l'unité (`Unite`) une fois pour toutes. Des mots ou des chiffres, jamais une phrase.
    public sealed class EchelleDuMode
    {
        public IReadOnlyList<Color> Teintes { get; } public bool Degrade { get; } public bool Paliers { get; } public IReadOnlyList<string> Etiquettes { get; }
        // L'unité des bornes d'une échelle à paliers ; nulle pour les autres.
        public string Unite { get; }
        public EchelleDuMode(bool degrade, IReadOnlyList<Color> teintes, string gauche, string milieu, string droite)
        {
            if (teintes == null || (degrade ? teintes.Count < 2 : teintes.Count != 3)) throw new ArgumentException(degrade ? "un dégradé de deux teintes au moins" : "trois pastilles");
            var etiquettes = new[] { gauche, milieu, droite }; if (etiquettes.Any(string.IsNullOrWhiteSpace)) throw new ArgumentException("trois étiquettes non vides");
            Degrade = degrade; Teintes = teintes.ToArray(); Etiquettes = etiquettes;
        }
        EchelleDuMode(IReadOnlyList<Color> teintes, IReadOnlyList<string> bornes, string unite)
        {
            if (teintes == null || teintes.Count < 2 || bornes == null || bornes.Count != teintes.Count - 1) throw new ArgumentException("des paliers : deux pastilles au moins, une borne entre deux");
            if (bornes.Any(string.IsNullOrWhiteSpace) || string.IsNullOrWhiteSpace(unite)) throw new ArgumentException("des bornes et une unité non vides");
            Paliers = true; Teintes = teintes.ToArray(); Unite = unite; Etiquettes = bornes.ToArray();
        }
        // Une échelle à paliers : `teintes`, du premier palier au dernier, et les `bornes` entre deux, en `unite`.
        public static EchelleDuMode EnPaliers(IReadOnlyList<Color> teintes, IReadOnlyList<string> bornes, string unite) => new EchelleDuMode(teintes, bornes, unite);
        // Le palier d'une valeur : le nombre de bornes qu'elle atteint, de 0 au nombre de bornes.
        public static int Palier(double valeur, IReadOnlyList<double> bornes) { int k = 0; while (k < bornes.Count && valeur >= bornes[k]) k++; return k; }
        // `n` teintes de `claire` à `foncee`, à pas égaux.
        public static Color[] Pas(Color claire, Color foncee, int n) => Enumerable.Range(0, n).Select(k => Color.Lerp(claire, foncee, k / (float)(n - 1))).ToArray();
    }

    // La densité de chaque lieu servi (`/lieux`) : ses habitants divisés par sa surface, deux nombres du monde dont la vue ne fait
    // que le rapport, pour que le bourg d'une cellule se lise à côté de ses campagnes. L'échelle a des paliers fixes en habitants par
    // km² (`BORNES`), les mêmes quelle que soit la carte servie, comme sur un atlas : un lieu de ville est foncé, une campagne claire,
    // et un même lieu garde sa teinte d'une lecture à l'autre tant que sa densité ne passe pas une borne.
    public sealed class RepartitionHabitants
    {
        // Les bornes des paliers, en habitants par km² : moins de 2, puis 2, 5, 10, 20, 40, et dès 80.
        public static readonly IReadOnlyList<double> BORNES = new[] { 2d, 5, 10, 20, 40, 80 };
        public const string UNITE = "hab./km²";
        // Les deux bouts de l'échelle : le papier, et le brun du socle tiré vers l'encre ; un palier par pas entre eux.
        public static readonly Color CLAIRE = SocleInterface.Couleur("papier"), FONCEE = Color.Lerp(SocleInterface.Couleur("secondaire"), SocleInterface.Couleur("encre"), .3f); // un brun d'encre : ni le bleu de la mer, ni le rouge de l'alerte
        public static readonly IReadOnlyList<Color> PALIERS = EchelleDuMode.Pas(CLAIRE, FONCEE, BORNES.Count + 1);
        static readonly System.Globalization.CultureInfo Fr = System.Globalization.CultureInfo.GetCultureInfo("fr-FR");
        readonly Dictionary<(long, long), double> densites = new Dictionary<(long, long), double>();
        public DateDuMonde Date { get; }
        public int Lieux => densites.Count;
        public RepartitionHabitants(LieuxLus lieux)
        {
            if (lieux == null || lieux.Cellules.Count == 0) throw new ArgumentException("lieux non lus");
            foreach (var cellule in lieux.Cellules) foreach (var lieu in cellule.Lieux)
            {
                if (lieu.Population < 0 || !(lieu.SurfaceKm2 > 0)) throw new ArgumentException("Habitants négatifs ou surface nulle d'un lieu servi");
                densites.Add((cellule.CellId, lieu.Rang), lieu.Population / lieu.SurfaceKm2);
            }
            if (densites.Count == 0) throw new ArgumentException("aucun lieu servi");
            Date = lieux.Date; TexteDuMonde.Date(Date);
        }
        // Une densité comme on la lit : au dixième sous 10 hab./km², à l'unité au-delà.
        public static string Densite(double d) => (d < 10 ? Math.Round(d, 1, MidpointRounding.AwayFromZero).ToString("0.#", Fr) : TexteDuMonde.Nombre((long)Math.Round(d, MidpointRounding.AwayFromZero))) + " " + UNITE;
        // La densité du lieu, en habitants par km².
        public double DensiteDe(long cellId, long rang) => densites.TryGetValue((cellId, rang), out double d) ? d : throw new ArgumentException("Habitants absents du lieu " + rang + " du territoire " + cellId);
        public bool Sert(long cellId, long rang) => densites.ContainsKey((cellId, rang));
        // Le palier du lieu, de 0 (moins de 2 hab./km²) au dernier (dès 80).
        public int Palier(long cellId, long rang) => EchelleDuMode.Palier(DensiteDe(cellId, rang), BORNES);
        // De 0 (clair) à 1 (foncé) : le palier du lieu rapporté au dernier.
        public float Position(long cellId, long rang) => Palier(cellId, rang) / (float)BORNES.Count;
        public Color Teinte(long cellId, long rang) => PALIERS[Palier(cellId, rang)];
        public EchelleDuMode Echelle => EchelleDuMode.EnPaliers(PALIERS, BORNES.Select(b => b.ToString("0.#", Fr)).ToArray(), UNITE);
        public void Dire(Bulle b) => b.Ligne("Lieux", TexteDuMonde.Nombre(Lieux)).Ligne("Relevé au", TexteDuMonde.Date(Date));
    }

    // La classe de relief servie de chaque terre (`/carte`), telle quelle : une teinte du socle par classe, du marais à la
    // haute montagne. Le terrain la dessine par l'altitude qu'il en a levée, fondue d'une classe à l'autre ; la teinte de la
    // classe reste celle de la terre sous un éclat. Une terre sans relief servi, ou d'une classe que le socle ne connaît pas,
    // est comptée et se peint en gris ; une carte dont aucune terre n'a de relief servi n'en montre pas.
    public sealed class ReliefDesTerres
    {
        readonly Dictionary<long, int> classes = new Dictionary<long, int>(); // l'indice dans `SocleInterface.TeintesDuRelief`, -1 sans relief servi
        public int SansRelief { get; }
        public ReliefDesTerres(CarteLue carte)
        {
            if (carte == null || carte.Cellules.Count == 0) throw new ArgumentException("carte non lue");
            var table = SocleInterface.TeintesDuRelief;
            foreach (var cellule in carte.Cellules)
            {
                if (classes.ContainsKey(cellule.CellId)) throw new ArgumentException("territoire dupliqué dans la carte");
                int k = -1; for (int i = 0; i < table.Count; i++) if (table[i].classe == cellule.Relief) k = i;
                classes.Add(cellule.CellId, k); if (k < 0) SansRelief++;
            }
            if (SansRelief == classes.Count) throw new ArgumentException("relief non servi par la carte");
        }
        // La classe servie de la terre ; null sans relief servi.
        public string ClasseDe(long cellId) { int k = Indice(cellId); return k < 0 ? null : SocleInterface.TeintesDuRelief[k].classe; }
        // Son nom, tel que la légende l'écrit ; nul sans relief servi, ou hors de la carte.
        public string NomDe(long cellId) => classes.TryGetValue(cellId, out int k) && k >= 0 ? SocleInterface.TeintesDuRelief[k].nom : null;
        public Color Teinte(long cellId) { int k = Indice(cellId); return k < 0 ? SocleInterface.Attenue : SocleInterface.TeintesDuRelief[k].teinte; }
        int Indice(long cellId) => classes.TryGetValue(cellId, out int k) ? k : throw new ArgumentException("Relief absent du territoire " + cellId);
        // Les teintes des classes, de la plus basse à la plus haute.
        public static Color[] Paliers => SocleInterface.TeintesDuRelief.Select(t => t.teinte).ToArray();
        // L'échelle fond les classes de la plus basse à la plus haute ; la basse, celle du milieu et la haute la nomment.
        public EchelleDuMode Echelle { get { var t = SocleInterface.TeintesDuRelief; return new EchelleDuMode(true, Paliers, t[0].nom, t[t.Count / 2].nom, t[t.Count - 1].nom); } }
        public void Dire(Bulle b) { if (SansRelief > 0) b.Ligne("Sans relief connu", CalquesCarte.Terres(SansRelief)); }
    }

    // Les jours de grain qui restent à chaque lieu servi (`/lieux`), tels que le mieux-vivre les lit : la nourriture moins la dette,
    // divisée par la ration de ses habitants. La teinte a des paliers fixes en mois de grain (`BORNES_EN_MOIS`) : vide ou endetté,
    // moins d'un mois, un à trois, trois à six, six à douze, un an et plus, du brun à l'or, les mêmes quelle que soit la carte
    // servie. Un lieu sans habitants n'a pas de réserve : gris.
    public sealed class VivresDesLieux
    {
        // Les bornes des paliers, en mois de grain, et ce que vaut un mois en jours : une année de 365 jours en douze.
        public static readonly IReadOnlyList<double> BORNES_EN_MOIS = new[] { 0d, 1, 3, 6, 12 };
        public const double JOURS_PAR_MOIS = 365d / 12d; public const string UNITE = "mois";
        public static readonly Color PLEIN = Color.Lerp(SocleInterface.Couleur("papier"), SocleInterface.Couleur("or-vieilli"), .8f),
            VIDE = Color.Lerp(SocleInterface.Couleur("cuivre"), SocleInterface.Couleur("encre"), .6f);
        public static readonly IReadOnlyList<Color> PALIERS = EchelleDuMode.Pas(VIDE, PLEIN, BORNES_EN_MOIS.Count + 1);
        // Les bornes en jours ; un lieu vide (aucune réserve, ou une dette) reste sous la première.
        static readonly double[] BORNES_EN_JOURS = BORNES_EN_MOIS.Select((m, k) => k == 0 ? double.Epsilon : m * JOURS_PAR_MOIS).ToArray();
        readonly Dictionary<(long, long), double?> reserves = new Dictionary<(long, long), double?>();
        public DateDuMonde Date { get; }
        public double Mediane { get; }
        public int Vides { get; } // lieux habités sans réserve, ou endettés
        public int SansHabitants { get; }
        public VivresDesLieux(LieuxLus lieux)
        {
            if (lieux == null || lieux.Cellules.Count == 0) throw new ArgumentException("lieux non lus");
            var servies = new List<double>();
            foreach (var cellule in lieux.Cellules) foreach (var lieu in cellule.Lieux)
            {
                reserves.Add((cellule.CellId, lieu.Rang), lieu.ReserveJours);
                if (lieu.ReserveJours is double r) { servies.Add(Math.Max(r, 0)); if (r <= 0) Vides++; } else SansHabitants++;
            }
            if (servies.Count == 0) throw new ArgumentException("aucun lieu habité servi");
            servies.Sort(); Mediane = servies[(servies.Count - 1) / 2];
            Date = lieux.Date; TexteDuMonde.Date(Date);
        }
        // Les jours de réserve servis du lieu ; null sans habitants.
        public double? JoursDe(long cellId, long rang) => reserves.TryGetValue((cellId, rang), out double? j) ? j : throw new ArgumentException("Réserve absente du lieu " + rang + " du territoire " + cellId);
        public bool Sert(long cellId, long rang) => reserves.ContainsKey((cellId, rang));
        // Le palier du lieu, de 0 (vide ou endetté) au dernier (un an et plus) ; -1 sans habitants.
        public int Palier(long cellId, long rang) { double? j = JoursDe(cellId, rang); return j == null ? -1 : EchelleDuMode.Palier(j.Value, BORNES_EN_JOURS); }
        public Color Teinte(long cellId, long rang) { int p = Palier(cellId, rang); return p < 0 ? SocleInterface.Attenue : PALIERS[p]; }
        static string Jours(double j) => TexteDuMonde.Jours((long)Math.Round(j, MidpointRounding.AwayFromZero));
        public EchelleDuMode Echelle => EchelleDuMode.EnPaliers(PALIERS, BORNES_EN_MOIS.Select(m => m.ToString("0", System.Globalization.CultureInfo.InvariantCulture)).ToArray(), UNITE);
        public void Dire(Bulle b)
        {
            b.Ligne("Lieux sans grain", TexteDuMonde.Nombre(Vides), Vides > 0 ? Ton.Mauvais : Ton.Bon).Ligne("La moitié a moins de", Jours(Mediane)); if (SansHabitants > 0) b.Ligne("Sans habitants, en gris", TexteDuMonde.Nombre(SansHabitants)); b.Ligne("Relevé au", TexteDuMonde.Date(Date));
        }
    }

    // Ce qui traverse chaque terre servie (`/commerce`) en un mois, en milliers de florins de marchandises : des paliers fixes (`BORNES`), du papier d'une terre que les
    // marchands évitent au cuivre sombre d'un grand carrefour, les mêmes d'une lecture à l'autre. Les routes elles-mêmes se dessinent par-dessus (`RoutesDesMarchands`).
    public sealed class CommerceDesTerres
    {
        public static readonly IReadOnlyList<double> BORNES = new[] { 2d, 5, 10, 20, 40 };
        public const double MILLE = 1000; public const string UNITE = "milliers de florins";
        public static readonly Color CLAIRE = SocleInterface.Couleur("papier"), FONCEE = Color.Lerp(SocleInterface.Couleur("cuivre"), SocleInterface.Couleur("encre"), .35f); // un cuivre : ni le bleu de la mer, ni l'or des routes
        public static readonly IReadOnlyList<Color> PALIERS = EchelleDuMode.Pas(CLAIRE, FONCEE, BORNES.Count + 1);
        static readonly System.Globalization.CultureInfo Fr = System.Globalization.CultureInfo.GetCultureInfo("fr-FR");
        public CommerceLu Lu { get; }
        public CommerceDesTerres(CommerceLu lu) { Lu = lu ?? throw new ArgumentException("commerce non lu"); TexteDuMonde.Date(lu.Date); }
        public bool Sert(long cellId) => Lu.Terre(cellId) != null;
        TerreDuCommerce De(long cellId) => Lu.Terre(cellId) ?? throw new ArgumentException("Commerce absent du territoire " + cellId);
        // Le palier de la terre, de 0 (moins de 2 000 florins par mois) au dernier (dès 40 000).
        public int Palier(long cellId) => EchelleDuMode.Palier(De(cellId).Florins / MILLE, BORNES);
        public Color Teinte(long cellId) => PALIERS[Palier(cellId)];
        public EchelleDuMode Echelle => EchelleDuMode.EnPaliers(PALIERS, BORNES.Select(b => b.ToString("0", Fr)).ToArray(), UNITE);
        static string Routes(long n) => n == 0 ? "aucune" : TexteDuMonde.Nombre(n);
        public void Dire(Bulle b)
        {
            b.Ligne("Route dorée", "vous laisse un péage").Ligne("Route brune", "passe ailleurs").Ligne("Tirets", "par mer");
            b.Ligne("Foires", TexteDuMonde.Nombre(Lu.Terres.Count(t => t.Foire != null))).Ligne("Relevé au", TexteDuMonde.Date(Lu.Date));
        }
        // Ce qui passe sur une terre, le péage qu'on y prend, et ce que son marché fait payer le grain.
        public void Dire(Bulle b, long cellId)
        {
            if (!(Lu.Terre(cellId) is TerreDuCommerce t)) return; if (t.Routes > 0) b.Ligne("Marchandises", TexteDuMonde.Nombre((long)Math.Round(t.Florins)) + " florins par mois").Ligne("Routes", Routes(t.Routes)); else b.Ligne("Marchandises", "aucune route", Ton.Sourd);
            b.Ligne("Péage", t.Peage + ", " + MotsDuPays.Part(t.PartDuPeage)); if (t.PrixDuGrain is double prix) b.Ligne("Grain", prix.ToString("0.0", Fr) + " florins la tonne"); if (t.Foire != null) b.Ligne("Foire", "ouverte", Ton.Bon);
        }
    }

    // Les guerres servies (`/guerres`) : les pays de l'agresseur et du défenseur de chacune, chaque maison ramenée au pays
    // des terres dont elle tient le bourg, et les terres qu'une armée assiège. Rien n'est déduit : un pays est en guerre
    // parce qu'une guerre servie le nomme.
    public sealed class BelligerantsDesPays
    {
        public static readonly Color ASSIEGEE = Color.Lerp(SocleInterface.Couleur("encre"), SocleInterface.Couleur("cuivre"), .35f), EN_PAIX = SocleInterface.Couleur("papier");
        readonly HashSet<string> enGuerre = new HashSet<string>(); readonly HashSet<long> assiegees = new HashSet<long>(); readonly List<(string agresseur, string defenseur, string nomDeLAgresseur, string nomDuDefenseur)> camps = new List<(string, string, string, string)>();
        public DateDuMonde Date { get; }
        public int Guerres { get; }
        public int Armees { get; }
        public IReadOnlyCollection<string> PaysEnGuerre => enGuerre;
        public IReadOnlyCollection<long> TerresAssiegees => assiegees;
        // Les absences nomment ce qui manque : celles des lectures de la carte de la guerre, ou une lecture encore en vol.
        public BelligerantsDesPays(GuerresLues guerres, TerresDeLaCarte terres, string absenceDesGuerres = null, string absenceDesTerres = null)
        {
            if (guerres == null) throw new ArgumentException(absenceDesGuerres ?? "guerres en lecture");
            if (terres == null) throw new ArgumentException(absenceDesTerres ?? "pays en lecture");
            foreach (var guerre in guerres.Guerres)
            {
                string agresseur = CarteDeLaGuerre.PaysDeLaMaison(terres, guerre.Agresseur), defenseur = CarteDeLaGuerre.PaysDeLaMaison(terres, guerre.Defenseur);
                enGuerre.Add(agresseur); enGuerre.Add(defenseur);
                camps.Add((agresseur, defenseur, terres.NomDuPays(agresseur) ?? SANS_NOM, terres.NomDuPays(defenseur) ?? SANS_NOM));
            }
            foreach (var armee in guerres.Armees) if (armee.Siege is long terre) assiegees.Add(terre);
            Guerres = guerres.Guerres.Count; Armees = guerres.Armees.Count; Date = guerres.Date; TexteDuMonde.Date(Date);
        }
        public bool EnGuerre(string pays) => pays != null && enGuerre.Contains(pays);
        public Color Teinte(long cellId, string pays, Color pigment) => assiegees.Contains(cellId) ? ASSIEGEE : EnGuerre(pays) ? pigment : EN_PAIX;
        // Sans guerre ni armée servie, il n'y a rien à échelonner : la légende le dit.
        public const string AUCUNE_ARMEE = "Aucune armée en campagne."; const string SANS_NOM = "pays sans nom"; const int GUERRES_DITES = 8;
        public bool EnCampagne => Guerres > 0 || Armees > 0;
        public EchelleDuMode Echelle => EnCampagne ? new EchelleDuMode(false, new[] { CalquesCarte.PIGMENT_TEMOIN, EN_PAIX, ASSIEGEE }, "en guerre", "en paix", "assiégée") : null;
        public void Dire(Bulle b)
        {
            foreach (var c in camps.Take(GUERRES_DITES)) b.Ligne(c.nomDeLAgresseur, "contre " + c.nomDuDefenseur); if (camps.Count > GUERRES_DITES) b.Ligne("Autres guerres", TexteDuMonde.Nombre(camps.Count - GUERRES_DITES));
            b.Ligne("Terres assiégées", TexteDuMonde.Nombre(assiegees.Count)).Ligne("Relevé au", TexteDuMonde.Date(Date));
        }
        // Ce que la guerre fait à une terre de ce pays : contre qui il se bat, et si on l'assiège.
        public void Dire(Bulle b, long cellId, string pays)
        {
            if (pays != null) foreach (var c in camps) if (c.agresseur == pays || c.defenseur == pays) b.Ligne("En guerre contre", c.agresseur == pays ? c.nomDuDefenseur : c.nomDeLAgresseur, Ton.Mauvais);
            if (assiegees.Contains(cellId)) b.Ligne("Assiégée", null, Ton.Mauvais);
        }
    }

    // Dans l'ordre de leurs boutons.
    public enum ModeDeCarte { Politique, Relief, Population, Vivres, Commerce, Guerres }

    // Ce qu'un mode lit pour se peindre, lu d'un coup avant qu'un seul lieu change de couleur : une donnée qui manque lève une
    // `ArgumentException` qui la nomme, et le mode le dit au lieu de peindre. Les terres lues portent les pays, en Politique
    // comme dans les autres modes ; nulles, les pays ne sont pas lus. Population et Vivres se lisent lieu par lieu (`/lieux`),
    // Commerce terre par terre (`/commerce`) ; la carte politique peint chaque lieu au pigment de son pays, en alerte (`alertes`) ou non : l'alerte se marque à part.
    public sealed class LectureDuMode
    {
        public ModeDeCarte Mode { get; }
        public TerresDeLaCarte Terres { get; }
        public RepartitionHabitants Population { get; }
        public ReliefDesTerres Relief { get; }
        public VivresDesLieux Vivres { get; }
        public CommerceDesTerres Commerce { get; }
        public BelligerantsDesPays Guerres { get; }
        readonly HashSet<(long, long)> alertes;
        public LectureDuMode(ModeDeCarte mode, LieuxLus lieux, CarteLue carte, TerresDeLaCarte terres, GuerresLues guerres, IEnumerable<(long cell, long rang)> alertes = null,
            string absenceDesLieux = null, string absenceDesTerres = null, string absenceDesGuerres = null, CommerceLu commerce = null, string absenceDuCommerce = null)
        {
            Mode = mode; Terres = terres; this.alertes = new HashSet<(long, long)>(alertes ?? new (long, long)[0]);
            if ((mode == ModeDeCarte.Population || mode == ModeDeCarte.Vivres) && lieux == null) throw new ArgumentException(absenceDesLieux ?? "lieux en lecture");
            if (mode == ModeDeCarte.Population) Population = new RepartitionHabitants(lieux);
            else if (mode == ModeDeCarte.Relief) Relief = new ReliefDesTerres(carte);
            else if (mode == ModeDeCarte.Vivres) Vivres = new VivresDesLieux(lieux);
            else if (mode == ModeDeCarte.Commerce) Commerce = new CommerceDesTerres(commerce ?? throw new ArgumentException(absenceDuCommerce ?? "commerce en lecture"));
            else if (mode == ModeDeCarte.Guerres) Guerres = new BelligerantsDesPays(guerres, terres, absenceDesGuerres, absenceDesTerres);
        }
        public static LectureDuMode Lire(ModeDeCarte mode, Lecture<LieuxLus> lieux, CarteLue carte, CarteDeLaGuerre guerre, IEnumerable<(long cell, long rang)> alertes = null, Lecture<CommerceLu> commerce = null) =>
            new LectureDuMode(mode, lieux != null && lieux.Presente ? lieux.Donnees : null, carte, guerre?.Terres, guerre?.Guerres, alertes, lieux?.Absence, guerre?.AbsenceDesTerres, guerre?.AbsenceDesGuerres, commerce != null && commerce.Presente ? commerce.Donnees : null, commerce?.Absence);
        // Le mode couvre-t-il ce lieu : sinon, l'exception qui le dit.
        public void Valider(long cellId, long rang)
        {
            if (Population != null && !Population.Sert(cellId, rang) || Vivres != null && !Vivres.Sert(cellId, rang) || Commerce != null && !Commerce.Sert(cellId)) throw new ArgumentException("Lieu " + rang + " du territoire " + cellId + " non servi");
            if (Relief != null) Relief.ClasseDe(cellId);
        }
        public bool EnAlerte(long cellId, long rang) => alertes.Contains((cellId, rang));
        // La teinte d'un lieu qu'un pays tient et dont le pigment est donné.
        // En Politique, un lieu en alerte garde le pigment de son pays : l'alerte est une marque posée sur lui (`LieuxDeCarte`), pas une teinte.
        public Color Teinte(long cellId, long rang, string pays, Color pigment) => Mode == ModeDeCarte.Relief ? Relief.Teinte(cellId)
            : Mode == ModeDeCarte.Population ? Population.Teinte(cellId, rang)
            : Mode == ModeDeCarte.Vivres ? Vivres.Teinte(cellId, rang)
            : Mode == ModeDeCarte.Commerce ? Commerce.Teinte(cellId)
            : Mode == ModeDeCarte.Guerres ? Guerres.Teinte(cellId, pays, pigment)
            : pigment;
        // L'échelle de la légende ; nulle quand il n'y a rien à échelonner : les pays, qui se nomment sur la carte, ou aucune armée en campagne.
        public EchelleDuMode Echelle => Relief?.Echelle ?? Population?.Echelle ?? Vivres?.Echelle ?? Commerce?.Echelle ?? Guerres?.Echelle;
        // Ce que la légende écrit quand elle n'a pas d'échelle ; nul : elle ne se montre pas.
        public string Message => Mode == ModeDeCarte.Politique ? (Terres == null ? CalquesCarte.PAYS_NON_LUS : null) : Echelle == null ? BelligerantsDesPays.AUCUNE_ARMEE : null;
        // Ce que les données du mode disent d'un lieu ; rien en Politique, dont le pays se nomme déjà, ni d'un lieu que le mode n'a pas lu.
        public void Dire(Bulle b, long cellId, long rang)
        {
            if (Population != null && Population.Sert(cellId, rang)) b.Ligne("Densité", RepartitionHabitants.Densite(Population.DensiteDe(cellId, rang)));
            if (Relief?.NomDe(cellId) is string relief) b.Ligne("Relief", relief);
            if (Vivres != null && Vivres.Sert(cellId, rang)) b.Ligne("À manger pour", MotsDuPays.Duree(Vivres.JoursDe(cellId, rang)));
            Commerce?.Dire(b, cellId); Guerres?.Dire(b, cellId, Terres?.PaysDuLieu(cellId, rang));
        }
        // Ce que les données du mode disent, ligne à ligne.
        public void Dire(Bulle b)
        {
            Relief?.Dire(b); Population?.Dire(b); Vivres?.Dire(b); Commerce?.Dire(b); Guerres?.Dire(b); if (Mode != ModeDeCarte.Politique) return; b.Ligne("Flèche", "plus de départs que d'arrivées");
            if (Terres != null) foreach (string e in Terres.Pays.Select(p => p.Ensemble).Where(e => e != null).Distinct().OrderBy(e => e, StringComparer.Ordinal)) b.Ligne("Liseré " + SocleInterface.MotDuLisere(e), e);
        }
    }

    // Une lecture du monde reprise hors du fil principal toutes les `periode` secondes, tant qu'un mode la demande. `Lue` : la dernière rendue, ou ce qui l'empêche ; nulle avant.
    public sealed class LectureReprise<T> where T : class
    {
        readonly string nom; readonly double periode; System.Threading.Tasks.Task<Lecture<T>> vol; double prochaine;
        public LectureReprise(string nom, double periode) { this.nom = nom; this.periode = periode; }
        public Lecture<T> Lue { get; private set; }
        public bool EnVol => vol != null && !vol.IsCompleted;
        public void Pas(double t, bool voulue, Func<Lecture<T>> lire)
        {
            if (vol != null && vol.IsCompleted) { var fini = vol; vol = null; Lue = fini.IsFaulted ? Lecture<T>.Absent(nom + " : " + fini.Exception.GetBaseException().Message) : fini.Result ?? Lecture<T>.Absent(nom + " : aucune réponse"); }
            if (vol != null || !voulue || t < prochaine) return; prochaine = t + periode; vol = System.Threading.Tasks.Task.Run(lire);
        }
    }

    // La carte peinte d'après le mode choisi : ce qu'il lit, la teinte de chaque lieu, et ce que sa légende en dit (`LegendeDeCarte`). Un mode dont la donnée manque
    // le dit, et la carte des pays se montre à sa place. Les noms des villes et les nombres des armées s'écrivent ici, en étiquettes d'écran.
    public sealed class CalquesCarte : MonoBehaviour
    {
        // La pastille d'un pays dans une échelle : un pigment d'atlas, qu'aucun mode ne prend pour l'une de ses teintes.
        public static readonly Color PIGMENT_TEMOIN = SocleInterface.Pigment(new Color(.45f, .6f, .85f));
        public const string PAYS_NON_LUS = "Pays en lecture…"; public const float FORCE_DU_LISERE = .55f;
        // Le jeton de ce que le joueur a choisi sur la carte : la terre gardée, le pays montré à l'accueil. L'or y dirait un liseré, celui du Saint-Empire.
        public const string MARQUE = "titre";
        // Les lieux servis se relisent toutes les `PERIODE_DES_LIEUX_S` tant que Population ou Vivres est montré, et le commerce tant que son mode l'est.
        public const float PERIODE_DES_LIEUX_S = 2f;
        // Le corps, en pixels sur un écran de 1080 de haut, d'un nom de ville et du nombre d'une armée : le même à toute
        // distance, jamais sous `POINTS_MIN`. Autour de l'encre, un liseré au papier du socle, large de `LISERE_PX`.
        public const float CORPS_DE_VILLE_PX = 17f, CORPS_DE_NOMBRE_PX = 16f, ECRAN_DE_REFERENCE_PX = 1080f, LISERE_PX = 1.2f, FORCE_DU_PAPIER = .85f;
        public const int POINTS_MIN = 9; public const string ETIQUETTES = "Étiquettes de la carte";
        CarteDessinee carte;
        Dictionary<long, Color> maisons; // la couleur de la maison de chaque terre dessinée, relevée une fois à la pose, jamais relue sur le terrain reteint
        Dictionary<long, string> departs; // le rattachement de chaque terre à la pose, relevé avec sa couleur : celui qui revient quand les pays ne sont pas lus
        Dictionary<long, long[]> rangsDesLieux; // les rangs des lieux que le terrain dessine, par terre
        // Les lieux servis ; nuls tant qu'aucune lecture n'a rendu. Le commerce de même, dont la maison du joueur (`Joueur`) dit quelles routes lui laissent un péage.
        readonly LectureReprise<LieuxLus> lectureDesLieux = new LectureReprise<LieuxLus>("lieux", PERIODE_DES_LIEUX_S); readonly LectureReprise<CommerceLu> lectureDuCommerce = new LectureReprise<CommerceLu>("commerce", PERIODE_DES_LIEUX_S);
        public Func<Lecture<LieuxLus>> LecteurDesLieux; public bool LieuxEnVol => lectureDesLieux.EnVol; public Lecture<LieuxLus> LieuxLus => lectureDesLieux.Lue;
        public Func<string, Lecture<CommerceLu>> LecteurDuCommerce; public Func<string> Joueur; public bool CommerceEnVol => lectureDuCommerce.EnVol; public Lecture<CommerceLu> CommerceLu => lectureDuCommerce.Lue;
        Lecture<LieuxLus> lieuxPeints; Lecture<CommerceLu> commercePeint; int alertesPeintes = -1;
        // Un texte posé sur la carte : ce qu'il dit, relevé une fois, ce qui le dessine, et l'étiquette d'écran qui le montre.
        sealed class TextePose { public TextMesh Nom; public Transform Place; public GameObject Objet; public MeshRenderer Rendu; public string Dit; public bool Capitale; public Text Etiquette; public int Points; public float Largeur; }
        TextePose[] noms;
        // L'étiquette d'écran de chaque texte posé sur la carte, et la toile qui les porte, sur la caméra de la carte.
        readonly Dictionary<TextMesh, Text> ecrites = new Dictionary<TextMesh, Text>();
        Canvas toileDesEtiquettes; readonly List<PlaqueDArmee> plaques = new List<PlaqueDArmee>();
        readonly List<Rect> etiquettes = new List<Rect>(), nombres = new List<Rect>(), villes = new List<Rect>(), capitales = new List<Rect>();
        LieuxDeCarte lieux; FlechesDeCarte fleches; LectureDuMode peinte; string absence; // la lecture peinte, ou ce qui manque au mode choisi
        GuerresLues guerresPeintes; // les guerres lues au dernier passage du mode Guerres
        AtlasDeCarte atlas; VillesDeCarte villesDeCarte; int versionDesTextes = -1; CarteDeLaGuerre guerre; int versionDesPays = -1, coloriageDesPays = -1; // les pays servis des terres, leur version et celle de leurs couleurs au dernier passage
        bool changement = true;
        public ModeDeCarte Mode { get; private set; }
        // Les batailles du monde, au-dessus des armées et avant tout nom.
        public SignesDeBataille Batailles { get; } = new SignesDeBataille();
        // Ce que les provinces ont bâti, tant que le mode laisse voir leurs villes et leur terre.
        public SignesDesTerroirs Terroirs { get; } = new SignesDesTerroirs();
        // Les routes des marchands et leurs foires, en mode Commerce seulement.
        public RoutesDesMarchands Routes { get; private set; } public SignesDesFoires Foires { get; } = new SignesDesFoires();
        public LegendeDeCarte Legende { get; private set; }

        public void Initialiser(CarteDessinee carte, Transform toile) { this.carte = carte; Routes = new RoutesDesMarchands(carte); Legende = new LegendeDeCarte(toile, Choisir, Dire); }
        public void Brancher(LieuxDeCarte lieux, FlechesDeCarte fleches, CarteDeLaGuerre guerre = null, AtlasDeCarte atlas = null, VillesDeCarte villes = null) { this.lieux = lieux; this.fleches = fleches; this.guerre = guerre; this.atlas = atlas; villesDeCarte = villes; }
        void OnDestroy() { Legende?.Detruire(); Routes?.Detruire(); }
        // Montre un autre mode. Un clic ne lit rien : la carte se repeint à l'image suivante.
        public void Choisir(ModeDeCarte mode) { if (mode == Mode) return; Mode = mode; changement = true; Legende.Tenir(mode); }

        // Le liseré d'un pays le long de sa frontière : son pigment, tiré vers l'encre pour se lire sur sa propre teinte comme sur le papier.
        public static Color Lisere(Color pays) => LisereDuPigment(SocleInterface.Pigment(pays));
        public static Color LisereDuPigment(Color pigment) => Color.Lerp(pigment, SocleInterface.Couleur("encre"), FORCE_DU_LISERE);
        // Le nombre de terres, au pluriel quand il le faut.
        public static string Terres(long n) => TexteDuMonde.Nombre(n) + (n > 1 ? " terres" : " terre");

        // Ce qu'un mode montre, en une phrase courte.
        public static Bulle DuMode(ModeDeCarte mode) => new Bulle(mode.ToString(), mode == ModeDeCarte.Politique ? "Le pays de chaque terre." : mode == ModeDeCarte.Relief ? "L'altitude du terrain." : mode == ModeDeCarte.Population ? "Les habitants par km²."
            : mode == ModeDeCarte.Vivres ? "Les mois de grain qui restent à chaque lieu." : mode == ModeDeCarte.Commerce ? "Les marchandises qui passent en un mois." : "Les pays en guerre et les terres assiégées.");
        // Ce qu'un mode dit au survol : ce qu'il montre, puis, quand il se montre, ce que ses données disent et ce qui n'a pas été lu.
        public Bulle Dire(ModeDeCarte mode)
        {
            var b = DuMode(mode); if (mode != Mode) return b; if (absence != null) return b.Non(absence); peinte?.Dire(b);
            if (mode == ModeDeCarte.Vivres && fleches != null) b.Ligne("Flèche orange", "prélevé pour votre siège").Ligne("Flèche violette", "dû à votre suzerain");
            if (guerre?.AbsenceDesGuerres != null) b.Ligne("Armées non lues", TexteDuMonde.Absence(guerre.AbsenceDesGuerres), Ton.Mauvais); if (atlas?.Absence != null) b.Ligne("Noms non lus", TexteDuMonde.Absence(atlas.Absence), Ton.Mauvais);
            return b;
        }
        // Ce que le mode montré dit de ce lieu, ajouté à son infobulle ; `Version` change quand il a autre chose à en dire.
        public void Completer(Bulle b, long cellule, long rang) => peinte?.Dire(b, cellule, rang);
        public int Version { get; private set; }
        // Ce que le mode montré lit du monde.
        void LireLeMode(double t)
        {
            lectureDesLieux.Pas(t, Mode == ModeDeCarte.Population || Mode == ModeDeCarte.Vivres, LecteurDesLieux ?? (lireLesLieux ??= LireDuService));
            maisonDuCommerce = Joueur?.Invoke(); lectureDuCommerce.Pas(t, Mode == ModeDeCarte.Commerce, lireLeCommerce ??= LireLeCommerceDuJoueur);
        }
        // Les lectures gardent leur fonction d'une image à l'autre ; celle du commerce lit la maison du jour quand elle part.
        Func<Lecture<LieuxLus>> lireLesLieux; Func<Lecture<CommerceLu>> lireLeCommerce; volatile string maisonDuCommerce;
        Lecture<CommerceLu> LireLeCommerceDuJoueur() { string maison = maisonDuCommerce; return LecteurDuCommerce != null ? LecteurDuCommerce(maison) : LireLeCommerce(maison); }
        Lecture<LieuxLus> LireDuService() { using (var client = new ClientLieux(carte.port, ClientLieux.DelaiMinimal)) return client.Lire(); }
        Lecture<CommerceLu> LireLeCommerce(string maison) { using (var client = new ClientCommerce(carte.port, ClientLieux.DelaiMinimal)) return client.Lire(maison); }
        void LateUpdate()
        {
            if (Legende == null || carte.CellulesPosees == 0) return;
            EspacerLesNoms();
            // La terre gardée est cernée d'ivoire, quelle que soit la couleur demandée : le rouge ne dit qu'un danger.
            if (carte.Marquee is long marquee) carte.Marquer(marquee, SocleInterface.Couleur(MARQUE));
            LireLeMode(Time.realtimeSinceStartupAsDouble);
            // Le mode Guerres repeint aussi quand de nouvelles guerres sont lues : elles changent sans que les pays changent. Population, Vivres et Commerce
            // repeignent à chaque lecture de ce qu'ils montrent, la carte politique quand les alertes changent. Après une faute, rien ne se repeint tant que rien ne bouge.
            int version = guerre != null ? guerre.Version : -1, coloriage = guerre != null ? guerre.Coloriage : -1; GuerresLues guerres = Mode == ModeDeCarte.Guerres ? guerre?.Guerres : null;
            var lieuxLus = Mode == ModeDeCarte.Population || Mode == ModeDeCarte.Vivres ? LieuxLus : null; int alertes = Mode == ModeDeCarte.Politique && lieux != null ? lieux.VersionDesAlertes : -1; var commerce = Mode == ModeDeCarte.Commerce ? CommerceLu : null;
            if (!changement && ReferenceEquals(lieuxLus, lieuxPeints) && ReferenceEquals(commerce, commercePeint) && alertes == alertesPeintes && version == versionDesPays && coloriage == coloriageDesPays && ReferenceEquals(guerres, guerresPeintes)) return;
            changement = false; lieuxPeints = lieuxLus; commercePeint = commerce; alertesPeintes = alertes; versionDesPays = version; coloriageDesPays = coloriage; guerresPeintes = guerres; peinte = null; absence = null; Version++;
            try
            {
                if (maisons == null)
                {
                    maisons = new Dictionary<long, Color>(); departs = new Dictionary<long, string>(); rangsDesLieux = new Dictionary<long, long[]>(); var terrain = carte.Terrain;
                    for (int r = 0; r < carte.Lue.Cellules.Count; r++)
                    {
                        long id = carte.Lue.Cellules[r].CellId; Color? maison = carte.TeinteDe(id); if (!maison.HasValue) continue;
                        maisons.Add(id, maison.Value); departs.Add(id, carte.PaysDe(id));
                        var rangs = new long[terrain.LieuxDe(r)]; for (int k = 0; k < rangs.Length; k++) rangs[k] = terrain.RangDuLieu(terrain.PremierLieuDe(r) + k); rangsDesLieux.Add(id, rangs);
                    }
                    // La mer du terrain est celle du fond ; elle s'éclaircit un peu vers le papier au rivage.
                    Color mer = SocleInterface.Couleur("mer"), papier = SocleInterface.Couleur("papier");
                    carte.camera.backgroundColor = mer; carte.Habiller(mer, Color.Lerp(mer, papier, .11f));
                    // Au-delà d'une coupe de la carte, le papier du socle.
                    carte.PeindreHorsCarte(papier);
                    // Les traits du terrain à l'encre ; les lignes d'eau, une mer tirée vers le papier.
                    Color encre = SocleInterface.Couleur("encre"); carte.Encrer(encre, encre, encre, Color.Lerp(mer, papier, .45f)); carte.EncrerLesCercles(SocleInterface.Couleur(MARQUE));
                    ReleverLesNoms();
                }
                ModeDeCarte mode = Mode; var lecture = LectureDuMode.Lire(mode, lieuxLus, carte.Lue, guerre, lieux?.EnAlerte, commerce);
                // Valider tous les lieux avant de changer une seule couleur.
                foreach (var paire in rangsDesLieux) foreach (long rang in paire.Value) lecture.Valider(paire.Key, rang);
                Peindre(lecture); peinte = lecture; Legende.Ecrire(mode, lecture.Echelle, lecture.Message);
            }
            catch (Exception e)
            {
                // Le mode dont la donnée manque le dit, et la carte politique se montre à sa place : jamais les couleurs d'un mode sous la légende d'un autre.
                if (maisons != null) Peindre(new LectureDuMode(ModeDeCarte.Politique, null, null, guerre?.Terres, null, lieux?.EnAlerte));
                absence = Indisponible(e.Message); Legende.Ecrire(Mode, null, absence);
            }
        }
        // Chaque lieu dessiné à la teinte du mode lu. Le pays servi et son liseré, sinon ceux de la puissance relevée au dessin :
        // la frontière suit le même pays que la teinte ; un lieu d'un autre pays que sa terre prend le pays et la couleur du sien.
        // En Relief, la terre se teint par la classe servie de sa cellule, et liserés, frontières et noms des pays s'effacent, les rattachements restent.
        // De près, la carte politique laisse voir la terre ; les autres modes se lisent par leur teinte, à toute hauteur.
        void Peindre(LectureDuMode lecture)
        {
            bool lus = lecture.Terres != null && guerre != null; var autres = new Dictionary<long, (string pays, Color pigment)>();
            foreach (var paire in maisons)
            {
                long cell = paire.Key; string pays = lus ? lecture.Terres.PaysDe(cell) : departs[cell];
                Color pigment = lus ? guerre.CouleurDuPays(pays) : SocleInterface.Pigment(paire.Value);
                carte.Rattacher(cell, pays, lus ? guerre.LisereDuPays(pays) : LisereDuPigment(pigment)); autres.Clear();
                if (lus)
                    foreach (var lieu in lecture.Terres.AutresPaysDe(cell)) { carte.RattacherLieu(cell, lieu.Rang, lieu.Pays, guerre.LisereDuPays(lieu.Pays)); autres[lieu.Rang] = (lieu.Pays, guerre.CouleurDuPays(lieu.Pays)); }
                foreach (long rang in rangsDesLieux[cell])
                {
                    var (duLieu, teinte) = autres.TryGetValue(rang, out var autre) ? autre : (pays, pigment);
                    carte.TeinterLieu(cell, rang, lecture.Teinte(cell, rang, duLieu, teinte));
                }
            }
            bool nu = lecture.Mode == ModeDeCarte.Relief; carte.MontrerLesPays(!nu); guerre?.MontrerLesNoms(!nu); carte.CouvrirLaTerre(lecture.Mode != ModeDeCarte.Politique, lecture.Mode != ModeDeCarte.Population);
            // Le liseré teint chaque pays de sa couleur le long de sa frontière : hors de la carte politique, il couvrirait la teinte du mode.
            // Les marques des départs ne se lisent que sur la carte politique, dont la légende les dit.
            carte.MontrerLesLiseres(lecture.Mode == ModeDeCarte.Politique); if (lieux != null) lieux.MontrerLesMarques(lecture.Mode == ModeDeCarte.Politique);
            if (lecture.Commerce != null) Routes.Poser(lecture.Commerce.Lu); Routes.Montrer(lecture.Commerce != null); Foires.Lire(lecture.Commerce?.Lu);
        }
        // Les textes posés sur la carte (les villes, les sièges de l'atlas), cachés compris, hors ceux de la guerre : relevés à la
        // pose de la carte, puis chaque fois que les villes en posent ou en retirent.
        void ReleverLesNoms()
        {
            var police = SocleInterface.Police(titre: true); versionDesTextes = villesDeCarte != null ? villesDeCarte.VersionDesTextes : -1;
            var poses = carte.GetComponentsInChildren<TextMesh>(true).Where(n => guerre == null || !guerre.Possede(n.transform)).ToArray();
            noms = poses.Select(n => new TextePose { Nom = n, Place = n.transform, Objet = n.gameObject, Rendu = n.GetComponent<MeshRenderer>(), Dit = n.text, Capitale = villesDeCarte != null && villesDeCarte.EstCapitale(n) }).OrderBy(p => p.Dit, StringComparer.Ordinal).ToArray();
            foreach (var nom in poses)
            {
                nom.font = police; nom.fontSize = 16;
                nom.GetComponent<MeshRenderer>().sharedMaterial = police.material;
                nom.color = SocleInterface.Couleur("encre");
            }
        }
        // Ce qu'un mode écrit quand sa donnée manque : elle se lit encore, ou elle ne se lit pas, et la carte des pays se montre à sa place.
        public const string EN_LECTURE = "En lecture…";
        public static string Indisponible(string raison) => raison.EndsWith("en lecture", StringComparison.Ordinal) ? EN_LECTURE : "Indisponible : " + TexteDuMonde.Absence(raison) + ". La carte des pays se montre à la place.";
        // Un nom de ville ou le nombre d'une armée est un texte posé sur la carte, qui dit où il est et ce qu'il dit ; il se
        // lit sur une étiquette d'écran, au même corps quelle que soit la distance, nette et bordée d'un liseré clair, centrée
        // sur le point de l'écran où le texte se trouve. Le texte posé lui-même ne se dessine plus : couché sur le sol à une
        // taille en km, il devenait illisible sous une caméra inclinée. Son `enabled` dit toujours s'il est montré.
        // Les plaques des armées se montrent toujours ; puis les noms des villes, chacun seulement s'il ne recouvre rien de déjà montré.
        // Un nom de pays lisible réserve la place de chacune de ses lettres : un nom de ville ne s'écrit pas dessus, et revient
        // quand la vue s'approche et que le nom du pays s'efface.
        void EspacerLesNoms()
        {
            if (noms == null || carte.camera == null) return;
            if (villesDeCarte != null && villesDeCarte.VersionDesTextes != versionDesTextes) ReleverLesNoms();
            etiquettes.Clear();
            // Un texte retiré de la carte emporte son étiquette.
            bool parti = false; foreach (var paire in ecrites) if (paire.Key == null) { parti = true; break; }
            if (parti)
            {
                var gardees = ecrites.Where(p => p.Key != null).ToList(); foreach (var paire in ecrites) if (paire.Key == null && paire.Value != null) Detruire(paire.Value.gameObject);
                ecrites.Clear(); foreach (var paire in gardees) ecrites.Add(paire.Key, paire.Value);
            }
            float pres = carte.camera.nearClipPlane; if (toileDesEtiquettes != null) toileDesEtiquettes.planeDistance = pres * 1.5f;
            nombres.Clear(); villes.Clear(); capitales.Clear();
            // Les textes posés le sont dans le monde : le regard s'y prend, et une seule fois pour tous.
            var regard = new Regard(carte.camera, null); var regardDeLaCarte = new Regard(carte.camera, carte.transform); if (guerre != null) { Plaquer(regard, pres); nombres.AddRange(etiquettes); Batailles.Poser(toileDesEtiquettes.transform, carte, guerre, carte.camera.pixelHeight / ECRAN_DE_REFERENCE_PX, etiquettes); }
            // Les foires passent avant les noms des pays : une seule lettre en ferait disparaître une.
            Foires.Poser(ouPoser ??= () => { Toile(); return toileDesEtiquettes.transform; }, carte, carte.camera.pixelHeight / ECRAN_DE_REFERENCE_PX, etiquettes); guerre?.ReserverLesNoms(carte.camera, etiquettes);
            // Les capitales passent avant l'atlas et les autres villes : seuls un nombre d'armée ou un nom de pays lisible les cachent.
            int points = Mathf.Max(POINTS_MIN, Mathf.RoundToInt(CORPS_DE_VILLE_PX * regard.Hauteur / ECRAN_DE_REFERENCE_PX)); float encre = villesDeCarte == null ? 1f : villesDeCarte.ForceDesNoms;
            foreach (TextePose nom in noms) if (nom.Capitale && Espacer(regard, pres, nom, points, encre)) capitales.Add(etiquettes[etiquettes.Count - 1]);
            atlas?.Ecriture?.Reserver(carte.camera, etiquettes); // les noms de l'atlas lisibles aussi
            foreach (TextePose nom in noms) if (!nom.Capitale) Espacer(regard, pres, nom, points, encre);
            // Ce que les provinces ont bâti passe après tous les noms : un dessin n'en fait disparaître aucun.
            Terroirs.Poser(ouPoser, carte, villesDeCarte, Mode == ModeDeCarte.Politique || Mode == ModeDeCarte.Relief || Mode == ModeDeCarte.Commerce, regardDeLaCarte, regard.Hauteur / ECRAN_DE_REFERENCE_PX, etiquettes);
            // De près, chaque lieu nommé dit son nom sous son bourg.
            desLieux ??= new NomsDesLieux(carte, ouPoser ??= () => { Toile(); return toileDesEtiquettes.transform; }); desLieux.Ecrire(carte.camera, etiquettes);
        }
        // Une seule fonction gardée pour toutes les images : une neuve à chaque image laisserait sa trace au ramasse-miettes.
        Func<Transform> ouPoser;
        NomsDesLieux desLieux; public NomsDesLieux NomsDesLieux => desLieux;
        // Les places, en pixels de l'écran, des nombres des armées montrés à la dernière image.
        public IReadOnlyList<Rect> PlacesDesNombres => nombres;
        // Les places, en pixels de l'écran, des noms de villes montrés à la dernière image.
        public IReadOnlyList<Rect> PlacesDesVilles => villes;
        // Les places des noms des capitales montrés à la dernière image (comptés aussi parmi les villes).
        public IReadOnlyList<Rect> PlacesDesCapitales => capitales;
        // L'étiquette d'écran d'un texte posé sur la carte ; null tant qu'il n'a pas été présenté.
        public Text EtiquetteDe(TextMesh nom) => nom != null && ecrites.TryGetValue(nom, out Text texte) ? texte : null;
        // La toile des étiquettes, sur la caméra de la carte, juste derrière son plan proche : une capture de cette caméra les voit.
        // Elle n'est pas un enfant direct de la carte : le cabinet éteint toute toile qui l'est, hors la sienne.
        void Toile()
        {
            if (toileDesEtiquettes != null) return; Transform porte = new GameObject(ETIQUETTES).transform; porte.SetParent(carte.transform, false);
            toileDesEtiquettes = new GameObject("Toile des étiquettes", typeof(RectTransform)).AddComponent<Canvas>(); toileDesEtiquettes.transform.SetParent(porte, false);
            toileDesEtiquettes.renderMode = RenderMode.ScreenSpaceCamera; toileDesEtiquettes.worldCamera = carte.camera; toileDesEtiquettes.planeDistance = carte.camera.nearClipPlane * 1.5f; toileDesEtiquettes.sortingOrder = -1;
        }
        Text Etiqueter(TextMesh nom)
        {
            if (ecrites.TryGetValue(nom, out Text deja) && deja != null) return deja; Toile();
            var texte = new GameObject(nom.name, typeof(RectTransform)).AddComponent<Text>(); texte.transform.SetParent(toileDesEtiquettes.transform, false);
            texte.font = SocleInterface.Police(titre: true); texte.fontStyle = FontStyle.Bold; texte.color = SocleInterface.Couleur("encre"); texte.alignment = TextAnchor.MiddleCenter; texte.raycastTarget = false; texte.supportRichText = false;
            texte.horizontalOverflow = HorizontalWrapMode.Overflow; texte.verticalOverflow = VerticalWrapMode.Overflow;
            var cadre = texte.rectTransform; cadre.anchorMin = cadre.anchorMax = Vector2.zero; cadre.pivot = new Vector2(.5f, .5f); cadre.sizeDelta = Vector2.zero;
            var lisere = texte.gameObject.AddComponent<Outline>(); Color papier = SocleInterface.Couleur("papier"); papier.a = FORCE_DU_PAPIER; lisere.effectColor = papier; lisere.effectDistance = new Vector2(LISERE_PX, -LISERE_PX);
            ecrites[nom] = texte; return texte;
        }
        // Aucune étiquette déjà montrée, ni aucune lettre d'un pays, n'est sous cette place.
        bool Libre(Rect place) { for (int k = 0; k < etiquettes.Count; k++) if (etiquettes[k].Overlaps(place)) return false; return true; }
        static void Detruire(UnityEngine.Object o) { if (Application.isPlaying) Destroy(o); else DestroyImmediate(o); }
        // La plaque de chaque armée, sur le point de son nombre ; de deux armées au même endroit, la seconde se range au-dessus de la première.
        void Plaquer(in Regard regard, float pres)
        {
            Toile(); float k = regard.Hauteur / ECRAN_DE_REFERENCE_PX; int points = Mathf.Max(POINTS_MIN, Mathf.RoundToInt(CORPS_DE_NOMBRE_PX * k)); var poses = guerre.ArmeesPosees; guerre.Plaques.Clear();
            for (int i = 0; i < Mathf.Max(poses.Count, plaques.Count); i++)
            {
                if (i >= plaques.Count) plaques.Add(new PlaqueDArmee(toileDesEtiquettes.transform)); PlaqueDArmee plaque = plaques[i]; if (i >= poses.Count || poses[i].Nombre == null) { plaque.Montree = false; continue; }
                var armee = poses[i]; MeshRenderer rendu = armee.RenduDuNombre; rendu.forceRenderingOff = true; Vector3 ecran = regard.Place(armee.Nombre.transform.position); bool visible = ecran.z > pres; rendu.enabled = visible; plaque.Montree = visible; if (!visible) continue;
                float large = plaque.Ecrire(armee.Compte, armee.Pays, armee.Armes, armee.Signe, guerre.Tenue == armee.Id || guerre.SousLaSouris == armee.Id, k, points), haut = PlaqueDArmee.HAUTEUR * k; var place = new Rect(ecran.x - large / 2f, ecran.y - haut / 2f, large, haut); while (!Libre(place)) place.y += haut + 2f;
                plaque.Cadre.anchoredPosition = place.center - regard.Ecran.min; etiquettes.Add(place); guerre.Plaques[armee.Id] = place;
            }
        }
        // La plaque de cette armée ; nulle si elle n'est pas montrée.
        public PlaqueDArmee PlaqueDe(long armee) { if (guerre != null) for (int i = 0; i < Mathf.Min(plaques.Count, guerre.ArmeesPosees.Count); i++) if (guerre.ArmeesPosees[i].Id == armee) return plaques[i].Montree ? plaques[i] : null; return null; }
        // Montre l'étiquette de ce texte, à ce corps et de cette force d'encre, si rien n'est déjà sous elle ; vrai si elle se montre.
        bool Espacer(in Regard regard, float pres, TextePose nom, int points, float encre)
        {
            if (nom.Nom == null) return false; if (nom.Etiquette == null) { nom.Etiquette = Etiqueter(nom.Nom); nom.Etiquette.text = nom.Dit; nom.Points = 0; nom.Rendu.forceRenderingOff = true; }
            // Un texte posé qu'on a éteint (une ville cachée derrière une plus grande) n'a pas d'étiquette ; derrière la caméra, rien ne se montre.
            Text texte = nom.Etiquette; bool visible = nom.Objet.activeInHierarchy;
            if (visible)
            {
                if (nom.Points != points) { texte.fontSize = nom.Points = points; nom.Largeur = texte.preferredWidth; }
                Vector3 ecran = regard.Place(nom.Place.position); float hauteur = 1.3f * points; var rect = new Rect(ecran.x - nom.Largeur / 2f - 3f, ecran.y - hauteur / 2f - 2f, nom.Largeur + 6f, hauteur + 4f);
                visible = ecran.z > pres && regard.Ecran.Contains(rect.center) && Libre(rect);
                if (visible)
                {
                    etiquettes.Add(rect); villes.Add(rect); Vector2 ici = (Vector2)ecran - regard.Ecran.min; if (texte.rectTransform.anchoredPosition != ici) texte.rectTransform.anchoredPosition = ici;
                    Color teinte = texte.color; if (teinte.a != encre) { teinte.a = encre; texte.color = teinte; }
                }
            }
            if (nom.Rendu.enabled != visible) nom.Rendu.enabled = visible; if (texte.enabled != visible) texte.enabled = visible; return visible;
        }
    }
}
