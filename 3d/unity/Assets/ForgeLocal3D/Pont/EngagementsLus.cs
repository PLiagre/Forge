using System.Collections.Generic;
using System.Linq;
using static Forge.Pont.Champs;

namespace Forge.Pont
{
    // Celui qui mène un camp. `Personne` : son identifiant, nul quand la maison n'a personne ; `Nom` : nul quand le monde ne suit pas les siens, il se lit alors par `ClientMaison`.
    // `Present` : il est sur le champ, et sa bataille peut lui coûter la vie. `Sort` : ce qu'elle lui a fait, nul quand il en sort indemne.
    public sealed class ChefDeCamp
    {
        public const string TUE = "tue", BLESSE = "blesse";
        public string Personne, Nom, Sort; public double Guerre; public bool Present;
        internal static ChefDeCamp Lire(Dictionary<string, object> chef, string c)
        {
            string sort = Champs.TexteOuNul(chef, c + ".sort"); if (sort != null && sort != TUE && sort != BLESSE) throw ServiceLocal.Refus(c + ".sort", TUE + ", " + BLESSE + " ou null", sort);
            return new ChefDeCamp { Personne = Champs.TexteOuNul(chef, c + ".personnage"), Nom = Champs.TexteOuNul(chef, c + ".nom"), Guerre = Champs.Nombre(chef, c + ".guerre"), Present = Champs.Vrai(chef, c + ".presence"), Sort = sort };
        }
    }

    // Un camp d'une bataille tel que la carte le lit : ses hommes au moment de la rencontre, arme par arme, ses armées et qui le mène. `Bilan` : nul tant que la bataille n'est pas finie.
    public sealed class CampEngage
    {
        public int Numero; public long Hommes, Pietons, Tireurs, Cavaliers; public string Role, Maison, Commande; public ChefDeCamp Chef; public List<long> Armees; public BilanDeCamp Bilan;
        public bool Assaillant => Role == CampDeBataille.ASSAILLANT;
    }

    // Ce qu'un assaut a fait à la place : ses pans percés, ses portes enfoncées, ses maisons brûlées et le grain emporté.
    public sealed class DommagesLus { public long Pans, Portes, Brulees; public double SacKg; }

    // Une place assaillie, et ce que l'assaillant a bâti devant elle. `Dommages` : nuls tant que l'assaut n'est pas fini.
    public sealed class AssautLu { public bool Muree; public long Echelles, Beliers, Machines, Breches; public DommagesLus Dommages; }

    // Une bataille du monde, de la rencontre à sa fin. `Retient` : aucun jour ne se joue tant qu'elle n'est pas finie. `RefusDeSeDerober` : nul quand le joueur le peut encore, à
    // la rencontre seulement. `Derobade` : le camp qui s'est dérobé, ou `PERSONNE`. `Assaut` : nul en rase campagne. `VivresKg` : ce que le vainqueur a pris au vaincu.
    public sealed class EngagementLu
    {
        public const string RENCONTRE = "rencontre", EN_COURS = "en_cours", FINIE = "finie", DEROBEE = "derobee"; public const int PERSONNE = -1;
        public long Identifiant, Tick, CellId, Rang, Guerre; public DateDuMonde Date; public string Etat, RefusDeSeDerober; public bool Retient; public CampEngage[] Camps; public int Derobade = PERSONNE; public IssueDeBataille Issue; public double VivresKg; public PointCarte Point; public AssautLu Assaut;

        // Le camp de cette maison, ou nul. Une bataille confiée reste celle de sa maison : son commandant change, pas elle.
        public CampEngage CampDe(string maison) => maison == null ? null : Camps.FirstOrDefault(c => c.Maison == maison);
        public CampEngage Contre(CampEngage camp) => Camps[1 - camp.Numero];
        // L'assaillant n'entre dans la place que s'il l'emporte ; la place tient dans tous les autres cas.
        public bool PlacePrise => Assaut != null && Issue != null && Issue.Vainqueur == 0 && Camps[0].Bilan.Restent > 0;
    }

    // Ce que les assiégeants ont bâti et ce qu'ils bâtissent. `Ouvrage` : le prochain, ou nul quand ils ont tout ; il est prêt dans `JoursRestants` jours. `DernierAssaut` : son tick.
    public sealed class TravauxDuSiege { public const string ECHELLE = "echelle", BELIER = "belier", MACHINE = "machine"; public long Echelles, Beliers, Machines, Bras, JoursRestants; public string Ouvrage; public long? DernierAssaut; }

    // Ce que le capitaine pense d'un assaut donné aujourd'hui : son mot, tel que le monde le dit, et ce qui l'explique. `Rapport` : nul quand personne ne défend la place.
    public sealed class AvisDuCapitaine { public const string PERDU = "perdu", HASARDEUX = "hasardeux", INCERTAIN = "incertain", FAVORABLE = "favorable", SUR = "sur"; public string Cle, Mot; public double? Rapport; public long Hommes, Garnison; public bool Pret; }

    // L'assaut qu'une armée pourrait donner : `Refus` nul, le monde le permet ; `Avis` nul, elle n'assiège rien.
    public sealed class AssautPossible { public string Refus; public AvisDuCapitaine Avis; }

    // Lit ces objets dans les réponses qui les portent (`/guerres`, `/guerres/ordres`). Une clé absente ou mal formée refuse la réponse en la nommant.
    static class LecteurDesEngagements
    {
        static readonly string[] ETATS = { EngagementLu.RENCONTRE, EngagementLu.EN_COURS, EngagementLu.FINIE, EngagementLu.DEROBEE }, ROLES = { CampDeBataille.ASSAILLANT, CampDeBataille.DEFENSEUR }, REGLES = { IssueDeBataille.DEROUTE, IssueDeBataille.REPLI, IssueDeBataille.NUIT }, OUVRAGES = { TravauxDuSiege.ECHELLE, TravauxDuSiege.BELIER, TravauxDuSiege.MACHINE };

        internal static EngagementLu Engagement(Dictionary<string, object> o, string c)
        {
            string etat = Parmi(o, c + ".etat", ETATS); var camps = Objets(o, c + ".camps").Select(x => Camp(x.objet, x.chemin, etat)).ToArray(); if (camps.Length != 2 || camps[0].Numero != 0 || camps[1].Numero != 1) throw ServiceLocal.Refus(c + ".camps", "deux camps, l'assaillant d'abord", (double)camps.Length);
            var point = Objet(o, c + ".point");
            var lu = new EngagementLu
            {
                Identifiant = ServiceLocal.Entier(o, c + ".identifiant", 0), Tick = ServiceLocal.Entier(o, c + ".tick", 0), CellId = ServiceLocal.Entier(o, c + ".cell_id", 0), Rang = ServiceLocal.Entier(o, c + ".rang", 0), Guerre = ServiceLocal.Entier(o, c + ".guerre", 0), Date = Jour(o, c + ".date"),
                Etat = etat, Retient = Vrai(o, c + ".retient"), Camps = camps, Derobade = Nul(o, c + ".derobade") ? EngagementLu.PERSONNE : NumeroDeCamp(o, c + ".derobade"), VivresKg = Kilos(o, c + ".vivres_kg"), Point = new PointCarte(Nombre(point, c + ".point.x_m"), Nombre(point, c + ".point.y_m")),
            };
            if (etat == EngagementLu.RENCONTRE) lu.RefusDeSeDerober = TexteOuNul(Objet(o, c + ".se_derober"), c + ".se_derober.refus");
            if (!Nul(o, c + ".issue")) { var i = Objet(o, c + ".issue"); lu.Issue = new IssueDeBataille { Vainqueur = NumeroDeCamp(i, c + ".issue.vainqueur"), Regle = Parmi(i, c + ".issue.regle", REGLES), Pas = (int)ServiceLocal.Entier(i, c + ".issue.pas", 0) }; }
            if (etat == EngagementLu.FINIE != (lu.Issue != null)) throw ServiceLocal.Refus(c + ".issue", etat == EngagementLu.FINIE ? "une issue" : "null tant qu'elle n'est pas finie", etat);
            if (o.ContainsKey("assaut")) lu.Assaut = Assaut(Objet(o, c + ".assaut"), c + ".assaut"); return lu;
        }

        static CampEngage Camp(Dictionary<string, object> o, string c, string etat)
        {
            var lu = new CampEngage
            {
                Numero = NumeroDeCamp(o, c + ".camp"), Role = Parmi(o, c + ".role", ROLES), Maison = Texte(o, c + ".maison"), Commande = Texte(o, c + ".commande"), Armees = Liste(o, c + ".armees").ConvertAll(v => v is double d ? (long)d : throw ServiceLocal.Refus(c + ".armees", "des numéros d'armées", v)),
                Chef = ChefDeCamp.Lire(Objet(o, c + ".chef"), c + ".chef"), Hommes = ServiceLocal.Entier(o, c + ".hommes", 0), Pietons = ServiceLocal.Entier(o, c + ".pietons", 0), Tireurs = ServiceLocal.Entier(o, c + ".tireurs", 0), Cavaliers = ServiceLocal.Entier(o, c + ".cavaliers", 0),
            };
            if (etat == EngagementLu.FINIE == Nul(o, c + ".bilan")) throw ServiceLocal.Refus(c + ".bilan", etat == EngagementLu.FINIE ? "un bilan" : "null tant qu'elle n'est pas finie", etat);
            if (Nul(o, c + ".bilan")) return lu; var b = Objet(o, c + ".bilan"); int N(string cle) => (int)ServiceLocal.Entier(b, c + ".bilan." + cle, 0); lu.Bilan = new BilanDeCamp { Morts = N("morts"), Blesses = N("blesses"), Fuyards = N("fuyards"), Restent = N("restent") }; return lu;
        }

        static AssautLu Assaut(Dictionary<string, object> o, string c)
        {
            var lu = new AssautLu { Muree = Vrai(o, c + ".muree"), Echelles = ServiceLocal.Entier(o, c + ".echelles", 0), Beliers = ServiceLocal.Entier(o, c + ".beliers", 0), Machines = ServiceLocal.Entier(o, c + ".machines", 0), Breches = ServiceLocal.Entier(o, c + ".breches", 0) };
            if (Nul(o, c + ".dommages")) return lu; var d = Objet(o, c + ".dommages");
            lu.Dommages = new DommagesLus { Pans = ServiceLocal.Entier(d, c + ".dommages.pans", 0), Portes = ServiceLocal.Entier(d, c + ".dommages.portes", 0), Brulees = ServiceLocal.Entier(d, c + ".dommages.brulees", 0), SacKg = Kilos(d, c + ".dommages.sac_kg") }; return lu;
        }

        internal static TravauxDuSiege Travaux(Dictionary<string, object> o, string c) => new TravauxDuSiege
        {
            Echelles = ServiceLocal.Entier(o, c + ".echelles", 0), Beliers = ServiceLocal.Entier(o, c + ".beliers", 0), Machines = ServiceLocal.Entier(o, c + ".machines", 0), Bras = ServiceLocal.Entier(o, c + ".bras", 0), JoursRestants = ServiceLocal.Entier(o, c + ".jours_restants", 0),
            Ouvrage = Nul(o, c + ".ouvrage") ? null : Parmi(o, c + ".ouvrage", OUVRAGES), DernierAssaut = Nul(o, c + ".dernier_assaut") ? (long?)null : ServiceLocal.Entier(o, c + ".dernier_assaut", 0),
        };

        internal static AssautPossible AssautDUneArmee(Dictionary<string, object> o, string c)
        {
            var lu = new AssautPossible { Refus = TexteOuNul(o, c + ".refus") }; if (Nul(o, c + ".avis")) return lu; var a = Objet(o, c + ".avis");
            lu.Avis = new AvisDuCapitaine { Cle = Texte(a, c + ".avis.cle"), Mot = Texte(a, c + ".avis.mot"), Rapport = Nul(a, c + ".avis.rapport") ? (double?)null : Nombre(a, c + ".avis.rapport"), Hommes = ServiceLocal.Entier(a, c + ".avis.hommes", 0), Garnison = ServiceLocal.Entier(a, c + ".avis.garnison", 0), Pret = Vrai(a, c + ".avis.pret") }; return lu;
        }

        internal static DateDuMonde Jour(Dictionary<string, object> o, string chemin) { var d = Objet(o, chemin); return new DateDuMonde(ServiceLocal.Entier(d, chemin + ".annee", 1), ServiceLocal.Entier(d, chemin + ".jour_de_l_annee", 1)); }
        static string Parmi(Dictionary<string, object> o, string chemin, string[] permis) { string t = Texte(o, chemin); return permis.Contains(t) ? t : throw ServiceLocal.Refus(chemin, string.Join(", ", permis), t); }
        static int NumeroDeCamp(Dictionary<string, object> o, string chemin) { long n = ServiceLocal.Entier(o, chemin, 0); return n < 2 ? (int)n : throw ServiceLocal.Refus(chemin, "0 ou 1", (double)n); }
    }
}
