using System;
using System.Collections.Generic;
using System.Collections.ObjectModel;
using System.Globalization;
using System.Net.Http;
namespace Forge.Pont
{
    // Le nom d'une mer ou d'une région, et le point de la carte où le lire.
    public sealed class NomDeLAtlas
    {
        public string Nom { get; } public PointCarte Point { get; }
        public NomDeLAtlas(string nom, PointCarte point) { Nom = nom ?? throw new ArgumentNullException(nameof(nom)); Point = point; }
    }
    // Un fleuve : son nom et ses lignes, de sa source à sa mer (le Nil en a deux), chacune d'au moins deux points.
    public sealed class FleuveDeLAtlas
    {
        public string Nom { get; } public IReadOnlyList<IReadOnlyList<PointCarte>> Lignes { get; }
        public FleuveDeLAtlas(string nom, IEnumerable<IEnumerable<PointCarte>> lignes)
        {
            Nom = nom ?? throw new ArgumentNullException(nameof(nom));
            var copie = new List<IReadOnlyList<PointCarte>>();
            foreach (var ligne in lignes ?? throw new ArgumentNullException(nameof(lignes))) copie.Add(new ReadOnlyCollection<PointCarte>(new List<PointCarte>(ligne ?? throw new ArgumentNullException(nameof(lignes)))));
            Lignes = new ReadOnlyCollection<IReadOnlyList<PointCarte>>(copie);
        }
    }
    // Le siège d'une maison : son nom, l'identifiant de la maison et son point.
    public sealed class SiegeDeLAtlas
    {
        public string Nom { get; } public string Maison { get; } public PointCarte Point { get; }
        public SiegeDeLAtlas(string nom, string maison, PointCarte point) { Nom = nom ?? throw new ArgumentNullException(nameof(nom)); Maison = maison ?? throw new ArgumentNullException(nameof(maison)); Point = point; }
    }
    // Le siège d'une maison qui est une ville de la carte : la maison, le nom de la ville et sa cellule.
    public sealed class VilleDUnSiege
    {
        public string Maison { get; } public string Ville { get; } public long CellId { get; }
        public VilleDUnSiege(string maison, string ville, long cellId) { Maison = maison ?? throw new ArgumentNullException(nameof(maison)); Ville = ville ?? throw new ArgumentNullException(nameof(ville)); CellId = cellId; }
    }
    // Un cours d'eau dessiné, de l'amont vers l'aval : ses points et sa largeur à chacun, en mètres. Nul nom : le service ne le nomme pas.
    public sealed class CoursDeLAtlas
    {
        public string Nom { get; } public IReadOnlyList<PointCarte> Points { get; } public IReadOnlyList<double> Largeurs { get; }
        public CoursDeLAtlas(string nom, IEnumerable<PointCarte> points, IEnumerable<double> largeurs)
        {
            Nom = nom; Points = new ReadOnlyCollection<PointCarte>(new List<PointCarte>(points ?? throw new ArgumentNullException(nameof(points))));
            Largeurs = new ReadOnlyCollection<double>(new List<double>(largeurs ?? throw new ArgumentNullException(nameof(largeurs))));
            if (Points.Count < 2 || Largeurs.Count != Points.Count) throw new ArgumentException("un cours d'eau a au moins deux points, et une largeur par point");
        }
    }
    // Un lac dessiné, que la carte des lieux ne découpe pas : son niveau en mètres et son contour, sans répéter le premier point.
    public sealed class LacDeLAtlas
    {
        public string Nom { get; } public double Niveau { get; } public IReadOnlyList<PointCarte> Contour { get; }
        public LacDeLAtlas(string nom, double niveau, IEnumerable<PointCarte> contour)
        {
            Nom = nom; Niveau = niveau; Contour = new ReadOnlyCollection<PointCarte>(new List<PointCarte>(contour ?? throw new ArgumentNullException(nameof(contour))));
            if (Contour.Count < 3) throw new ArgumentException("un lac se ferme d'au moins trois points");
        }
    }
    // Les noms et les eaux de la carte tels que `/atlas` les sert, dans l'ordre servi. Version : celle de la carte figée (nulle quand le service la sert nulle).
    public sealed class AtlasLu
    {
        public string Version { get; } public IReadOnlyList<FleuveDeLAtlas> Fleuves { get; } public IReadOnlyList<NomDeLAtlas> Mers { get; }
        public IReadOnlyList<NomDeLAtlas> Regions { get; } public IReadOnlyList<SiegeDeLAtlas> Sieges { get; }
        public IReadOnlyList<VilleDUnSiege> SiegesEnVille { get; }
        public IReadOnlyList<CoursDeLAtlas> Cours { get; } public IReadOnlyList<LacDeLAtlas> Lacs { get; }
        public AtlasLu(string version, IEnumerable<FleuveDeLAtlas> fleuves, IEnumerable<NomDeLAtlas> mers, IEnumerable<NomDeLAtlas> regions, IEnumerable<SiegeDeLAtlas> sieges, IEnumerable<VilleDUnSiege> siegesEnVille, IEnumerable<CoursDeLAtlas> cours, IEnumerable<LacDeLAtlas> lacs)
        {
            Version = version;
            Fleuves = new ReadOnlyCollection<FleuveDeLAtlas>(new List<FleuveDeLAtlas>(fleuves ?? throw new ArgumentNullException(nameof(fleuves))));
            Mers = new ReadOnlyCollection<NomDeLAtlas>(new List<NomDeLAtlas>(mers ?? throw new ArgumentNullException(nameof(mers))));
            Regions = new ReadOnlyCollection<NomDeLAtlas>(new List<NomDeLAtlas>(regions ?? throw new ArgumentNullException(nameof(regions))));
            Sieges = new ReadOnlyCollection<SiegeDeLAtlas>(new List<SiegeDeLAtlas>(sieges ?? throw new ArgumentNullException(nameof(sieges))));
            SiegesEnVille = new ReadOnlyCollection<VilleDUnSiege>(new List<VilleDUnSiege>(siegesEnVille ?? throw new ArgumentNullException(nameof(siegesEnVille))));
            Cours = new ReadOnlyCollection<CoursDeLAtlas>(new List<CoursDeLAtlas>(cours ?? throw new ArgumentNullException(nameof(cours))));
            Lacs = new ReadOnlyCollection<LacDeLAtlas>(new List<LacDeLAtlas>(lacs ?? throw new ArgumentNullException(nameof(lacs))));
        }
    }
    // GET /atlas sur 127.0.0.1. Une faute refuse toute la réponse et nomme la clé ; une absence du service devient une absence qui nomme sa cause.
    // Rien ne se recalcule : les points sont ceux que le service sert en mètres EPSG:3035, et une clé absente est une faute.
    public sealed class ClientAtlas : IDisposable
    {
        const string Projection = "EPSG:3035";
        readonly ServiceLocal atlas;
        public ClientAtlas(int port, TimeSpan delai) { atlas = new ServiceLocal(port, delai, "atlas : "); }
        public void Dispose() => atlas.Dispose();
        public Lecture<AtlasLu> Lire() => atlas.Demander(HttpMethod.Get, "/atlas", Atlas);
        static AtlasLu Atlas(Dictionary<string, object> racine)
        {
            object crs = ServiceLocal.Valeur(racine, "crs");
            if (!(crs is string projection) || projection != Projection) throw ServiceLocal.Refus("crs", "\"" + Projection + "\"", crs);
            object version = ServiceLocal.Valeur(racine, "version");
            if (version != null && !(version is string texte && !string.IsNullOrWhiteSpace(texte))) throw ServiceLocal.Refus("version", "un texte non vide ou null", version);
            var fleuves = new List<FleuveDeLAtlas>();
            foreach (var (chemin, f) in Objets(racine, "fleuves")) fleuves.Add(new FleuveDeLAtlas(Texte(f, chemin + ".nom"), Lignes(f, chemin + ".lignes")));
            var mers = new List<NomDeLAtlas>();
            foreach (var (chemin, m) in Objets(racine, "mers")) mers.Add(new NomDeLAtlas(Texte(m, chemin + ".nom"), Point(m, chemin)));
            var regions = new List<NomDeLAtlas>();
            foreach (var (chemin, r) in Objets(racine, "regions")) regions.Add(new NomDeLAtlas(Texte(r, chemin + ".nom"), Point(r, chemin)));
            var sieges = new List<SiegeDeLAtlas>();
            foreach (var (chemin, s) in Objets(racine, "sieges")) sieges.Add(new SiegeDeLAtlas(Texte(s, chemin + ".nom"), Texte(s, chemin + ".maison"), Point(s, chemin)));
            var enVille = new List<VilleDUnSiege>();
            foreach (var (chemin, s) in Objets(racine, "sieges_en_ville")) enVille.Add(new VilleDUnSiege(Texte(s, chemin + ".maison"), Texte(s, chemin + ".ville"), ServiceLocal.Entier(s, chemin + ".cell_id", 0)));
            var cours = new List<CoursDeLAtlas>();
            foreach (var (chemin, c) in Objets(racine, "cours"))
            {
                List<PointCarte> points = Trace(c, chemin + ".points_m", 2); double[] largeurs = Nombres(c, chemin + ".largeurs_m");
                if (largeurs.Length != points.Count) throw new ServiceLocal.Refusee("clé " + chemin + ".largeurs_m : une largeur par point attendue, reçu " + largeurs.Length.ToString(CultureInfo.InvariantCulture) + " pour " + points.Count.ToString(CultureInfo.InvariantCulture));
                for (int k = 0; k < largeurs.Length; k++) if (!(largeurs[k] > 0)) throw ServiceLocal.Refus(chemin + ".largeurs_m[" + k.ToString(CultureInfo.InvariantCulture) + "]", "une largeur positive", largeurs[k]);
                cours.Add(new CoursDeLAtlas(TexteOuNul(c, chemin + ".nom"), points, largeurs));
            }
            var lacs = new List<LacDeLAtlas>();
            foreach (var (chemin, l) in Objets(racine, "lacs"))
                lacs.Add(new LacDeLAtlas(TexteOuNul(l, chemin + ".nom"), ServiceLocal.Nombre(ServiceLocal.Valeur(l, chemin + ".niveau_m"), chemin + ".niveau_m"), Trace(l, chemin + ".points_m", 3)));
            return new AtlasLu((string)version, fleuves, mers, regions, sieges, enVille, cours, lacs);
        }
        // Un tableau de nombres, et un tracé servi à plat : x puis y de chaque point.
        static double[] Nombres(Dictionary<string, object> objet, string chemin)
        {
            object brut = ServiceLocal.Valeur(objet, chemin); var tableau = brut as List<object> ?? throw ServiceLocal.Refus(chemin, "un tableau", brut); var nombres = new double[tableau.Count];
            for (int k = 0; k < nombres.Length; k++) nombres[k] = tableau[k] is double nombre ? nombre : throw ServiceLocal.Refus(chemin + "[" + k.ToString(CultureInfo.InvariantCulture) + "]", "un nombre fini", tableau[k]);
            return nombres;
        }
        static List<PointCarte> Trace(Dictionary<string, object> objet, string chemin, int pointsMin)
        {
            double[] plats = Nombres(objet, chemin);
            if (plats.Length % 2 != 0 || plats.Length < 2 * pointsMin) throw new ServiceLocal.Refusee("clé " + chemin + " : au moins " + pointsMin.ToString(CultureInfo.InvariantCulture) + " points de deux nombres attendus, reçu " + plats.Length.ToString(CultureInfo.InvariantCulture) + " nombres");
            var points = new List<PointCarte>(plats.Length / 2); for (int k = 0; k < plats.Length; k += 2) points.Add(new PointCarte(plats[k], plats[k + 1]));
            return points;
        }
        // Les lignes d'un fleuve : au moins une, chacune d'au moins deux points.
        static List<List<PointCarte>> Lignes(Dictionary<string, object> fleuve, string chemin)
        {
            object brut = ServiceLocal.Valeur(fleuve, chemin); var tableau = brut as List<object> ?? throw ServiceLocal.Refus(chemin, "un tableau", brut);
            if (tableau.Count == 0) throw new ServiceLocal.Refusee("clé " + chemin + " : au moins une ligne attendue, reçu 0");
            var lignes = new List<List<PointCarte>>(tableau.Count);
            for (int i = 0; i < tableau.Count; i++)
            {
                string c = chemin + "[" + i.ToString(CultureInfo.InvariantCulture) + "]";
                var points = tableau[i] as List<object> ?? throw ServiceLocal.Refus(c, "un tableau de points", tableau[i]);
                if (points.Count < 2) throw new ServiceLocal.Refusee("clé " + c + " : au moins 2 points attendus, reçu " + points.Count.ToString(CultureInfo.InvariantCulture));
                var ligne = new List<PointCarte>(points.Count);
                for (int j = 0; j < points.Count; j++)
                {
                    string cp = c + "[" + j.ToString(CultureInfo.InvariantCulture) + "]";
                    ligne.Add(Point(points[j] as Dictionary<string, object> ?? throw ServiceLocal.Refus(cp, "un objet", points[j]), cp));
                }
                lignes.Add(ligne);
            }
            return lignes;
        }
        // Un point : ses mètres en x et en y, tels que servis.
        static PointCarte Point(Dictionary<string, object> point, string chemin) =>
            new PointCarte(ServiceLocal.Nombre(ServiceLocal.Valeur(point, chemin + ".x_m"), chemin + ".x_m"), ServiceLocal.Nombre(ServiceLocal.Valeur(point, chemin + ".y_m"), chemin + ".y_m"));
        // Les objets d'un tableau, chacun avec son chemin (`mers[0]`).
        static List<(string chemin, Dictionary<string, object> objet)> Objets(Dictionary<string, object> parent, string chemin)
        {
            object brut = ServiceLocal.Valeur(parent, chemin); var tableau = brut as List<object> ?? throw ServiceLocal.Refus(chemin, "un tableau", brut);
            var liste = new List<(string, Dictionary<string, object>)>(tableau.Count);
            for (int i = 0; i < tableau.Count; i++)
            {
                string c = chemin + "[" + i.ToString(CultureInfo.InvariantCulture) + "]";
                liste.Add((c, tableau[i] as Dictionary<string, object> ?? throw ServiceLocal.Refus(c, "un objet", tableau[i])));
            }
            return liste;
        }
        static string TexteOuNul(Dictionary<string, object> objet, string chemin) => ServiceLocal.Valeur(objet, chemin) == null ? null : Texte(objet, chemin);
        static string Texte(Dictionary<string, object> objet, string chemin)
        { object brut = ServiceLocal.Valeur(objet, chemin); return brut is string texte && !string.IsNullOrWhiteSpace(texte) ? texte : throw ServiceLocal.Refus(chemin, "un texte non vide", brut); }
    }
}
