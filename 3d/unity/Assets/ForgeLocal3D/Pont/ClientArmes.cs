using System;
using System.Collections.Generic;
using System.Collections.ObjectModel;
using System.Linq;
using System.Net.Http;
using static Forge.Pont.Champs;

namespace Forge.Pont
{
    // Une pièce posée sur un écu : ce qu'elle est, ses émaux, combien de fois elle s'y répète, où elle se pose, et si elle regarde à droite au lieu de la gauche.
    public sealed class PieceDArmes { public string Nature { get; internal set; } public IReadOnlyList<string> Emaux { get; internal set; } public int Nombre { get; internal set; } public string Place { get; internal set; } public bool Contournee { get; internal set; } }

    // Un écu : sa partition et ses émaux, puis ses pièces, de la première posée à la dernière. Une partition à quartiers n'a ni émail ni pièce à elle : elle a ses
    // quartiers, dans l'ordre du blason ; un écartelé qui n'en a que deux les répète, le premier au quatrième, le deuxième au troisième. `SurLeTout` : un petit écu posé au cœur du grand, ou rien.
    public sealed class EcuLu
    {
        // Les partitions. Un fascé, un bandé : des bandes égales de deux émaux, au nombre de `Nombre`.
        public const string PLEIN = "plein", POINTS_EQUIPOLES = "points_equipoles", FASCE = "fasce", BANDE = "bande", FUSELE = "fusele", ECARTELE = "ecartele", ECARTELE_EN_SAUTOIR = "ecartele_en_sautoir", PARTI = "parti", COUPE = "coupe";
        // Les pièces qui sont des formes de l'écu ; une fasce et une bande ont le nom de leur partition.
        public const string CROIX = "croix", SAUTOIR = "sautoir", CHEF = "chef", CHEF_ENDENTE = "chef_endente", PAL = "pal", BANDE_ECHIQUETEE = "bande_echiquetee", COTICE = "cotice", BORDURE = "bordure", BORDURE_ENGRELEE = "bordure_engrelee", LAMBEL = "lambel";
        // Où une pièce se pose : au milieu du champ (à trois, deux et un), l'une sur l'autre, semée, le long du bord, sur une bande, de part et d'autre d'elle, ou en chef.
        public const string CHAMP = "champ", EN_PAL = "en_pal", SEME = "seme", ORLE = "orle", EN_BANDE = "en_bande", COTOYANT = "cotoyant", EN_CHEF = "chef";
        public static readonly IReadOnlyList<string> PARTITIONS = Array.AsReadOnly(new[] { PLEIN, POINTS_EQUIPOLES, FASCE, BANDE, FUSELE, ECARTELE, ECARTELE_EN_SAUTOIR, PARTI, COUPE });
        public static readonly IReadOnlyList<string> PIECES = Array.AsReadOnly(new[] { CROIX, SAUTOIR, CHEF, CHEF_ENDENTE, FASCE, PAL, BANDE, BANDE_ECHIQUETEE, COTICE, BORDURE, BORDURE_ENGRELEE, LAMBEL });
        public static readonly IReadOnlyList<string> MEUBLES = Array.AsReadOnly(new[]
        {
            "lion", "lion_couronne", "lion_a_queue_fourchue", "lion_burele", "lion_a_la_hache", "leopard_lionne", "leopard", "lion_de_saint_marc", "aigle", "aigle_couronnee", "aigle_bicephale", "alerion", "griffon", "guivre", "rencontre_de_buffle",
            "bars_adosses", "demi_ramure", "fleur_de_lis", "lis_epanoui", "feuille_d_ortie", "arbre_arrache", "coeur", "chateau", "clefs_en_sautoir", "couronne", "roue", "perron", "char", "croix_de_jerusalem", "quinas", "colonnes_de_gediminas",
            "moucheture", "croisette", "rais_d_escarboucle", "chaines_de_navarre", "croix_aux_betas", "crancelin", "trescheur",
        });
        public static readonly IReadOnlyList<string> PLACES = Array.AsReadOnly(new[] { CHAMP, EN_PAL, SEME, ORLE, EN_BANDE, COTOYANT, EN_CHEF });
        public static readonly IReadOnlyList<string> EMAUX = Array.AsReadOnly(new[] { "or", "argent", "gueules", "azur", "sable", "sinople", "pourpre" });
        static readonly IReadOnlyList<string> NATURES = PIECES.Concat(MEUBLES).ToList();
        public string Partition { get; internal set; }
        public IReadOnlyList<string> Emaux { get; internal set; }
        public int Nombre { get; internal set; }
        public IReadOnlyList<PieceDArmes> Pieces { get; internal set; }
        public IReadOnlyList<EcuLu> Quartiers { get; internal set; }
        public EcuLu SurLeTout { get; internal set; }

        // Combien d'émaux demande une partition, et combien de quartiers.
        internal static int EmauxDe(string partition) => partition == PLEIN ? 1 : partition == POINTS_EQUIPOLES || partition == FASCE || partition == BANDE || partition == FUSELE ? 2 : 0;
        internal static bool Tient(string partition, int n) => partition == ECARTELE ? n == 2 || n == 4 : partition == PARTI ? n == 2 || n == 3 : partition == COUPE || partition == ECARTELE_EN_SAUTOIR ? n == 2 : n == 0;
        internal static IReadOnlyList<string> Natures => NATURES;
    }
    // Les armes d'un pays : son blason en toutes lettres, et l'écu à dessiner.
    public sealed class ArmesDUnPays { public string Pays { get; internal set; } public string Blason { get; internal set; } public EcuLu Ecu { get; internal set; } }

    // Les armes que le monde connaît, une fiche par pays. Un pays sans fiche n'a pas d'armes connues : la vue lui laisse un écu uni.
    public sealed class ArmesLues
    {
        public IReadOnlyList<ArmesDUnPays> Toutes { get; }
        readonly Dictionary<string, ArmesDUnPays> parPays = new Dictionary<string, ArmesDUnPays>();
        internal ArmesLues(IReadOnlyList<ArmesDUnPays> toutes) { Toutes = toutes; foreach (var a in toutes) parPays[a.Pays] = a; }
        public ArmesDUnPays De(string pays) => pays != null && parPays.TryGetValue(pays, out var armes) ? armes : null;
    }

    // GET /armes. Une clé absente, ou un mot que la vue ne sait pas dessiner, refuse la réponse en la nommant.
    public sealed class ClientArmes : IDisposable
    {
        readonly ServiceLocal service;
        public ClientArmes(int port, TimeSpan delai) { service = new ServiceLocal(port, delai, "armes : "); }
        public void Dispose() => service.Dispose();
        public Lecture<ArmesLues> Lire() => service.Demander(HttpMethod.Get, "/armes", Armes);
        public static Lecture<ArmesLues> Relire(string json) => Champs.Relire(json, "armes : ", Armes);

        static ArmesLues Armes(Dictionary<string, object> r)
        {
            var toutes = new List<ArmesDUnPays>(); var vus = new HashSet<string>();
            foreach (var (o, c) in Objets(r, "armes"))
            {
                string pays = Texte(o, c + ".pays"); if (!vus.Add(pays)) throw ServiceLocal.Refus(c + ".pays", "un pays qui n'a qu'une fiche", pays);
                toutes.Add(new ArmesDUnPays { Pays = pays, Blason = Texte(o, c + ".blason"), Ecu = Ecu(Objet(o, c + ".ecu"), c + ".ecu") });
            }
            return new ArmesLues(new ReadOnlyCollection<ArmesDUnPays>(toutes));
        }
        static EcuLu Ecu(Dictionary<string, object> o, string c)
        {
            var e = new EcuLu
            {
                Partition = Parmi(o, c + ".partition", EcuLu.PARTITIONS), Emaux = Emaux(o, c + ".emaux"), Nombre = (int)ServiceLocal.Entier(o, c + ".nombre", 1),
                Pieces = Objets(o, c + ".pieces").Select(p => Piece(p.objet, p.chemin)).ToList(), Quartiers = Objets(o, c + ".quartiers").Select(q => Ecu(q.objet, q.chemin)).ToList(),
                SurLeTout = Nul(o, c + ".sur_le_tout") ? null : Ecu(Objet(o, c + ".sur_le_tout"), c + ".sur_le_tout"),
            };
            int emaux = EcuLu.EmauxDe(e.Partition); if (e.Emaux.Count != emaux) throw ServiceLocal.Refus(c + ".emaux", emaux + " émaux pour cette partition", (double)e.Emaux.Count);
            if (!EcuLu.Tient(e.Partition, e.Quartiers.Count)) throw ServiceLocal.Refus(c + ".quartiers", "les quartiers de cette partition", (double)e.Quartiers.Count);
            return e;
        }
        static PieceDArmes Piece(Dictionary<string, object> o, string c) => new PieceDArmes
        {
            Nature = Parmi(o, c + ".piece", EcuLu.Natures), Emaux = Emaux(o, c + ".emaux", 1), Nombre = (int)ServiceLocal.Entier(o, c + ".nombre", 1), Place = Parmi(o, c + ".place", EcuLu.PLACES), Contournee = Vrai(o, c + ".contourne"),
        };
        static IReadOnlyList<string> Emaux(Dictionary<string, object> o, string c, int aumoins = 0)
        {
            var emaux = Textes(o, c); foreach (string e in emaux) if (!EcuLu.EMAUX.Contains(e)) throw ServiceLocal.Refus(c, "des émaux parmi " + string.Join(", ", EcuLu.EMAUX), e);
            return emaux.Count >= aumoins ? emaux : throw ServiceLocal.Refus(c, "un émail au moins", null);
        }
        static string Parmi(Dictionary<string, object> o, string c, IReadOnlyList<string> mots) { string mot = Texte(o, c); return mots.Contains(mot) ? mot : throw ServiceLocal.Refus(c, "un mot parmi " + string.Join(", ", mots), mot); }
    }
}
