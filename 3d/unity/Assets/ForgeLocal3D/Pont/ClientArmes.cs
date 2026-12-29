using System;
using System.Collections.Generic;
using System.Collections.ObjectModel;
using System.Linq;
using System.Net.Http;
using static Forge.Pont.Champs;

namespace Forge.Pont
{
    // Une pièce posée sur un écu : ce qu'elle est, ses émaux, et combien de fois elle s'y répète.
    public sealed class PieceDArmes { public string Nature { get; internal set; } public IReadOnlyList<string> Emaux { get; internal set; } public int Nombre { get; internal set; } }

    // Un écu : sa partition et ses émaux, puis ses pièces, de la première posée à la dernière. Un écartelé n'a ni émail ni pièce à lui : il a deux
    // quartiers, le premier et le quatrième, puis le deuxième et le troisième.
    public sealed class EcuLu
    {
        public const string PLEIN = "plein", ECARTELE = "ecartele", POINTS_EQUIPOLES = "points_equipoles", BANDE = "bande";
        public const string CROIX = "croix", CHEF = "chef", BORDURE = "bordure", FLEUR_DE_LIS = "fleur_de_lis", SEMIS_DE_FLEURS_DE_LIS = "semis_de_fleurs_de_lis";
        public static readonly IReadOnlyList<string> PARTITIONS = Array.AsReadOnly(new[] { PLEIN, ECARTELE, POINTS_EQUIPOLES, BANDE });
        public static readonly IReadOnlyList<string> PIECES = Array.AsReadOnly(new[] { CROIX, CHEF, BORDURE, FLEUR_DE_LIS, SEMIS_DE_FLEURS_DE_LIS });
        public static readonly IReadOnlyList<string> EMAUX = Array.AsReadOnly(new[] { "or", "argent", "gueules", "azur", "sable", "sinople" });
        public string Partition { get; internal set; }
        public IReadOnlyList<string> Emaux { get; internal set; }
        public int Nombre { get; internal set; }
        public IReadOnlyList<PieceDArmes> Pieces { get; internal set; }
        public IReadOnlyList<EcuLu> Quartiers { get; internal set; }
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
                Pieces = Objets(o, c + ".pieces").Select(p => new PieceDArmes { Nature = Parmi(p.objet, p.chemin + ".piece", EcuLu.PIECES), Emaux = Emaux(p.objet, p.chemin + ".emaux", 1), Nombre = (int)ServiceLocal.Entier(p.objet, p.chemin + ".nombre", 1) }).ToList(),
                Quartiers = Objets(o, c + ".quartiers").Select(q => Ecu(q.objet, q.chemin)).ToList(),
            };
            int emaux = e.Partition == EcuLu.ECARTELE ? 0 : e.Partition == EcuLu.PLEIN ? 1 : 2, quartiers = e.Partition == EcuLu.ECARTELE ? 2 : 0;
            if (e.Emaux.Count != emaux) throw ServiceLocal.Refus(c + ".emaux", emaux + " émaux pour cette partition", (double)e.Emaux.Count);
            if (e.Quartiers.Count != quartiers) throw ServiceLocal.Refus(c + ".quartiers", quartiers + " quartiers pour cette partition", (double)e.Quartiers.Count);
            return e;
        }
        static IReadOnlyList<string> Emaux(Dictionary<string, object> o, string c, int aumoins = 0)
        {
            var emaux = Textes(o, c); foreach (string e in emaux) if (!EcuLu.EMAUX.Contains(e)) throw ServiceLocal.Refus(c, "des émaux parmi " + string.Join(", ", EcuLu.EMAUX), e);
            return emaux.Count >= aumoins ? emaux : throw ServiceLocal.Refus(c, "un émail au moins", null);
        }
        static string Parmi(Dictionary<string, object> o, string c, IReadOnlyList<string> mots) { string mot = Texte(o, c); return mots.Contains(mot) ? mot : throw ServiceLocal.Refus(c, "un mot parmi " + string.Join(", ", mots), mot); }
    }
}
