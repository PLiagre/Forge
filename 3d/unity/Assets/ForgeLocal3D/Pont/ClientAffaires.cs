using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Net.Http;
using static Forge.Pont.Champs;

namespace Forge.Pont
{
    // Un allié entré dans une guerre : la tête du camp qu'il a rejoint, et depuis quel jour du monde.
    public sealed class AllieEnGuerre { public string Maison, Tete; public long Depuis; }
    // Une guerre déclarée : sa cause telle que le monde la dit (nulle : aucune ne lui est connue), ceux qui l'ont rejointe, et le jour où elle s'épuiserait sans nouvelle avancée.
    // L'agresseur et le défenseur mènent chacun leur camp : la paix se fait entre eux.
    public sealed class GuerreEnCours
    {
        public long Identifiant, Debut; public string Agresseur, Defenseur, Cause, Texte; public DateDuMonde Epuisement; public List<AllieEnGuerre> Allies = new List<AllieEnGuerre>();
        // La tête du camp où cette maison se bat ; nulle si elle n'est d'aucun.
        public string Tete(string maison) => maison == null ? null : maison == Agresseur || maison == Defenseur ? maison : Allies.FirstOrDefault(a => a.Maison == maison)?.Tete;
        // La tête de l'autre camp, vue de cette maison ; nulle si elle n'est d'aucun.
        public string Adversaire(string maison) { string tete = Tete(maison); return tete == null ? null : tete == Agresseur ? Defenseur : Agresseur; }
        public bool Mene(string maison) => maison != null && (maison == Agresseur || maison == Defenseur);
        // Ces deux maisons s'y battent l'une contre l'autre.
        public bool Oppose(string une, string autre) => Tete(une) is string ici && Tete(autre) is string la && ici != la;
    }
    public sealed class TreveLue { public long Identifiant; public string Une, Autre, Cause; public DateDuMonde Fin; public string Avec(string maison) => Une == maison ? Autre : Autre == maison ? Une : null; }
    // Un siège : la place, qui l'assiège, qui la tient, le tick où il s'est ouvert, ses habitants d'alors et ceux qui restent ; puis ses défenseurs, ses murs, ses brèches et
    // ce que les assiégeants bâtissent.
    public sealed class SiegeLu { public long CellId, Debut, Habitants, Restent, Garnison, MursM, Breches; public bool Muree; public string Assiegeant, Defenseur; public TravauxDuSiege Travaux; }
    // Ce qu'un côté cède dans une paix : des terres, du grain, son hommage.
    public sealed class PartDePaix { public List<int> Terres = new List<int>(); public double GrainKg; public bool Hommage; public bool Vide => Terres.Count == 0 && GrainKg <= 0 && !Hommage; }

    // Les affaires de guerre du monde au jour servi (`GET /guerres`) : les guerres, les sièges, les batailles et les trêves. La carte lit de la même réponse les armées et
    // les places prises (`ClientGuerre`) ; une paix proposée se lit parmi les décisions du pays (`ClientPage`).
    public sealed class AffairesDeGuerre
    {
        public long Tick; public DateDuMonde Date;
        public List<GuerreEnCours> Guerres = new List<GuerreEnCours>(); public List<TreveLue> Treves = new List<TreveLue>(); public List<SiegeLu> Sieges = new List<SiegeLu>(); public List<EngagementLu> Batailles = new List<EngagementLu>();
    }

    // Une raison d'accepter ou de refuser une paix, et ce qu'elle pèse.
    public sealed class RaisonDePaix { public string Nom, Texte; public double Points; }
    // Une terre qu'un pays peut céder, et ceux de ses habitants qui y vivent.
    public sealed class TerreACeder { public long CellId, Habitants; }
    // Les termes d'une paix, vus de son auteur.
    public sealed class TermesDePaix
    {
        public PartDePaix Donne = new PartDePaix(), Recoit = new PartDePaix(); public long TreveAnnees;
        static string N(double v) => v.ToString("R", CultureInfo.InvariantCulture);
        static string Cote(PartDePaix p) => "{\"terres\":[" + string.Join(",", p.Terres) + "],\"grain_kg\":" + N(p.GrainKg) + ",\"hommage\":" + (p.Hommage ? "true" : "false") + "}";
        public string EnJson => "{\"donne\":" + Cote(Donne) + ",\"recoit\":" + Cote(Recoit) + ",\"treve_annees\":" + N(TreveAnnees) + "}";
    }
    // La paix que `Maison` proposerait à `Cible` : pourquoi le monde refuserait le dépôt (nul : il passe), ce que l'autre en penserait, et ce que chacun
    // peut mettre dans une paix, `Mes…` pour la maison, `Ses…` pour l'autre.
    public sealed class DevisDePaix
    {
        public string Maison, Cible, Refus; public bool? Accepte; public double Total, MonGrainKg, SonGrainKg; public long TreveAnnees, TreveMinimum, TreveMaximum;
        public List<RaisonDePaix> Raisons = new List<RaisonDePaix>(); public List<TerreACeder> MesTerres = new List<TerreACeder>(), SesTerres = new List<TerreACeder>();
    }

    // Lit GET /guerres et GET /guerres/paix. Une clé absente ou mal formée refuse la réponse en la nommant.
    public sealed class ClientAffaires : IDisposable
    {
        readonly ServiceLocal guerres, paix;
        public ClientAffaires(int port, TimeSpan delai) { guerres = new ServiceLocal(port, delai, "guerres : "); paix = new ServiceLocal(port, delai, "paix : "); }
        public void Dispose() { guerres.Dispose(); paix.Dispose(); }
        public Lecture<AffairesDeGuerre> Lire() => guerres.Demander(HttpMethod.Get, "/guerres", Affaires);
        // Sans termes, le monde rend la paix blanche, avec la trêve la plus courte.
        public Lecture<DevisDePaix> LireLaPaix(string maison, string cible, TermesDePaix termes = null) => paix.Demander(HttpMethod.Get, "/guerres/paix?maison=" + Uri.EscapeDataString(maison) + "&cible=" + Uri.EscapeDataString(cible) + (termes == null ? "" : "&termes=" + Uri.EscapeDataString(termes.EnJson)), Devis);
        public static Lecture<AffairesDeGuerre> Relire(string json) => Champs.Relire(json, "guerres : ", Affaires);
        public static Lecture<DevisDePaix> RelireLaPaix(string json) => Champs.Relire(json, "paix : ", Devis);

        static AffairesDeGuerre Affaires(Dictionary<string, object> r)
        {
            var lues = new AffairesDeGuerre { Tick = ServiceLocal.Entier(r, "tick", 0), Date = ServiceLocal.Date(r) };
            foreach (var (o, c) in Objets(r, "guerres"))
            {
                var (cause, texte) = Raison(o, c + ".raison");
                var g = new GuerreEnCours { Identifiant = ServiceLocal.Entier(o, c + ".identifiant", 0), Agresseur = Texte(o, c + ".agresseur"), Defenseur = Texte(o, c + ".defenseur"), Debut = ServiceLocal.Entier(o, c + ".debut", 0), Cause = cause, Texte = texte, Epuisement = LecteurDesEngagements.Jour(o, c + ".s_epuise_le") };
                foreach (var (a, p) in Objets(o, c + ".allies"))
                {
                    var allie = new AllieEnGuerre { Maison = Texte(a, p + ".maison"), Tete = Texte(a, p + ".tete"), Depuis = ServiceLocal.Entier(a, p + ".depuis", 0) }; if (!g.Mene(allie.Tete)) throw ServiceLocal.Refus(p + ".tete", "l'agresseur ou le défenseur", allie.Tete); g.Allies.Add(allie);
                }
                lues.Guerres.Add(g);
            }
            foreach (var (o, c) in Objets(r, "treves"))
            {
                var maisons = Textes(o, c + ".maisons"); if (maisons.Count != 2) throw ServiceLocal.Refus(c + ".maisons", "deux maisons", (double)maisons.Count);
                lues.Treves.Add(new TreveLue { Identifiant = ServiceLocal.Entier(o, c + ".identifiant", 0), Une = maisons[0], Autre = maisons[1], Cause = Raison(o, c + ".raison").cause, Fin = LecteurDesEngagements.Jour(o, c + ".date_de_fin") });
            }
            // Un siège peut s'être ouvert avant le premier jour du monde : son tick est alors négatif.
            foreach (var (o, c) in Objets(r, "sieges"))
                lues.Sieges.Add(new SiegeLu
                {
                    CellId = ServiceLocal.Entier(o, c + ".cell_id", 0), Assiegeant = Texte(o, c + ".assiegeant"), Defenseur = TexteOuNul(o, c + ".defenseur"), Debut = ServiceLocal.Entier(o, c + ".debut", long.MinValue), Habitants = ServiceLocal.Entier(o, c + ".habitants", 0), Restent = ServiceLocal.Entier(o, c + ".restent", 0),
                    Garnison = ServiceLocal.Entier(o, c + ".garnison", 0), Muree = Vrai(o, c + ".muree"), MursM = ServiceLocal.Entier(o, c + ".murs_m", 0), Breches = ServiceLocal.Entier(o, c + ".breches", 0), Travaux = LecteurDesEngagements.Travaux(Objet(o, c + ".travaux"), c + ".travaux"),
                });
            foreach (var (o, c) in Objets(r, "batailles")) lues.Batailles.Add(LecteurDesEngagements.Engagement(o, c));
            return lues;
        }

        static DevisDePaix Devis(Dictionary<string, object> r)
        {
            var d = new DevisDePaix { Maison = Texte(r, "maison"), Cible = Texte(r, "cible"), Refus = TexteOuNul(r, "refus"), TreveAnnees = Nul(r, "termes") ? 0 : ServiceLocal.Entier(Objet(r, "termes"), "termes.treve_annees", 0) };
            var treve = Objet(r, "treve_permise"); d.TreveMinimum = ServiceLocal.Entier(treve, "treve_permise.minimum", 0); d.TreveMaximum = ServiceLocal.Entier(treve, "treve_permise.maximum", d.TreveMinimum);
            var grain = Objet(r, "grain_libre_kg"); d.MonGrainKg = Kilos(grain, "grain_libre_kg.maison"); d.SonGrainKg = Kilos(grain, "grain_libre_kg.cible"); var terres = Objet(r, "terres_cedables"); d.MesTerres = ACeder(terres, "terres_cedables.maison"); d.SesTerres = ACeder(terres, "terres_cedables.cible");
            if (Nul(r, "avis")) return d;
            var a = Objet(r, "avis"); d.Accepte = Vrai(a, "avis.accepte"); d.Total = Nombre(a, "avis.total");
            foreach (var (o, c) in Objets(a, "avis.raisons")) d.Raisons.Add(new RaisonDePaix { Nom = Texte(o, c + ".nom"), Texte = Texte(o, c + ".texte"), Points = Nombre(o, c + ".points") });
            return d;
        }

        static List<TerreACeder> ACeder(Dictionary<string, object> r, string chemin) => Objets(r, chemin).Select(t => new TerreACeder { CellId = ServiceLocal.Entier(t.objet, t.chemin + ".cell_id", 0), Habitants = ServiceLocal.Entier(t.objet, t.chemin + ".habitants", 0) }).ToList();
        static (string cause, string texte) Raison(Dictionary<string, object> o, string chemin) { if (Nul(o, chemin)) return (null, null); var r = Objet(o, chemin); return (TexteOuNul(r, chemin + ".nom"), Texte(r, chemin + ".texte")); }
    }
}
