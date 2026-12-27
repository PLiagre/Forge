using System;
using System.Collections.Generic;
using System.Linq;
using System.Net.Http;
using static Forge.Pont.Champs;

namespace Forge.Pont
{
    // Une guerre déclarée : sa cause telle que le monde la dit (nulle : aucune ne lui est connue) et le jour où elle s'épuiserait sans nouvelle avancée.
    public sealed class GuerreEnCours
    {
        public long Identifiant, Debut; public string Agresseur, Defenseur, Cause, Texte; public DateDuMonde Epuisement;
        // L'autre camp, vu de cette maison ; nul si elle n'est ni l'un ni l'autre.
        public string Adversaire(string maison) => Agresseur == maison ? Defenseur : Defenseur == maison ? Agresseur : null;
    }
    public sealed class TreveLue { public long Identifiant; public string Une, Autre, Cause; public DateDuMonde Fin; public string Avec(string maison) => Une == maison ? Autre : Autre == maison ? Une : null; }
    // Un siège : la place, qui l'assiège, qui la tient, le tick où il s'est ouvert, ses habitants d'alors et ceux qui restent.
    public sealed class SiegeLu { public long CellId, Debut, Habitants, Restent; public string Assiegeant, Defenseur; }
    // Ce qu'un côté cède dans une paix : des terres, du grain, son hommage.
    public sealed class PartDePaix { public List<int> Terres; public double GrainKg; public bool Hommage; public bool Vide => Terres.Count == 0 && GrainKg <= 0 && !Hommage; }
    // Une paix proposée par `De` à `A`. `Donne` et `Recoit` sont vus de son auteur.
    public sealed class PropositionLue { public long Identifiant, Guerre, Tick, TreveAnnees; public string De, A, Etat; public PartDePaix Donne, Recoit; public bool EnAttente => Etat == "en_attente"; }

    // Les affaires de guerre du monde au jour servi (`GET /guerres`) : les guerres, les sièges, les trêves et les paix proposées. La carte lit de la même
    // réponse les armées et les places prises (`ClientGuerre`).
    public sealed class AffairesDeGuerre
    {
        public long Tick; public DateDuMonde Date;
        public List<GuerreEnCours> Guerres = new List<GuerreEnCours>(); public List<TreveLue> Treves = new List<TreveLue>(); public List<SiegeLu> Sieges = new List<SiegeLu>(); public List<PropositionLue> Propositions = new List<PropositionLue>();
    }

    // Une raison d'accepter ou de refuser une paix, et ce qu'elle pèse.
    public sealed class RaisonDePaix { public string Texte; public double Points; }
    // La paix blanche que `Maison` proposerait à `Cible` : pourquoi le monde refuserait le dépôt (nul : il passe), et ce que l'autre en penserait.
    public sealed class DevisDePaix { public string Maison, Cible, Refus; public bool? Accepte; public double Total; public long TreveAnnees; public List<RaisonDePaix> Raisons = new List<RaisonDePaix>(); }

    // Lit GET /guerres et GET /guerres/paix. Une clé absente ou mal formée refuse la réponse en la nommant.
    public sealed class ClientAffaires : IDisposable
    {
        static readonly string[] ETATS = { "en_attente", "acceptee", "refusee", "caduque" };
        readonly ServiceLocal guerres, paix;
        public ClientAffaires(int port, TimeSpan delai) { guerres = new ServiceLocal(port, delai, "guerres : "); paix = new ServiceLocal(port, delai, "paix : "); }
        public void Dispose() { guerres.Dispose(); paix.Dispose(); }
        public Lecture<AffairesDeGuerre> Lire() => guerres.Demander(HttpMethod.Get, "/guerres", Affaires);
        public Lecture<DevisDePaix> LireLaPaix(string maison, string cible) => paix.Demander(HttpMethod.Get, "/guerres/paix?maison=" + Uri.EscapeDataString(maison) + "&cible=" + Uri.EscapeDataString(cible), Devis);
        public static Lecture<AffairesDeGuerre> Relire(string json) => Champs.Relire(json, "guerres : ", Affaires);
        public static Lecture<DevisDePaix> RelireLaPaix(string json) => Champs.Relire(json, "paix : ", Devis);

        static AffairesDeGuerre Affaires(Dictionary<string, object> r)
        {
            var lues = new AffairesDeGuerre { Tick = ServiceLocal.Entier(r, "tick", 0), Date = ServiceLocal.Date(r) };
            foreach (var (o, c) in Objets(r, "guerres"))
            {
                var (cause, texte) = Raison(o, c + ".raison");
                lues.Guerres.Add(new GuerreEnCours { Identifiant = ServiceLocal.Entier(o, c + ".identifiant", 0), Agresseur = Texte(o, c + ".agresseur"), Defenseur = Texte(o, c + ".defenseur"), Debut = ServiceLocal.Entier(o, c + ".debut", 0), Cause = cause, Texte = texte, Epuisement = Jour(o, c + ".s_epuise_le") });
            }
            foreach (var (o, c) in Objets(r, "treves"))
            {
                var maisons = Textes(o, c + ".maisons"); if (maisons.Count != 2) throw ServiceLocal.Refus(c + ".maisons", "deux maisons", (double)maisons.Count);
                lues.Treves.Add(new TreveLue { Identifiant = ServiceLocal.Entier(o, c + ".identifiant", 0), Une = maisons[0], Autre = maisons[1], Cause = Raison(o, c + ".raison").cause, Fin = Jour(o, c + ".date_de_fin") });
            }
            foreach (var (o, c) in Objets(r, "sieges"))
                lues.Sieges.Add(new SiegeLu { CellId = ServiceLocal.Entier(o, c + ".cell_id", 0), Assiegeant = Texte(o, c + ".assiegeant"), Defenseur = TexteOuNul(o, c + ".defenseur"), Debut = ServiceLocal.Entier(o, c + ".debut", 0), Habitants = ServiceLocal.Entier(o, c + ".habitants", 0), Restent = ServiceLocal.Entier(o, c + ".restent", 0) });
            foreach (var (o, c) in Objets(r, "propositions"))
            {
                var t = Objet(o, c + ".termes"); string etat = Texte(o, c + ".etat"); if (!ETATS.Contains(etat)) throw ServiceLocal.Refus(c + ".etat", string.Join(", ", ETATS), etat);
                lues.Propositions.Add(new PropositionLue { Identifiant = ServiceLocal.Entier(o, c + ".identifiant", 0), Guerre = ServiceLocal.Entier(o, c + ".guerre", 0), Tick = ServiceLocal.Entier(o, c + ".tick", 0), De = Texte(o, c + ".de"), A = Texte(o, c + ".a"), Etat = etat, TreveAnnees = ServiceLocal.Entier(t, c + ".termes.treve_annees", 0), Donne = Cede(t, c + ".termes.donne"), Recoit = Cede(t, c + ".termes.recoit") });
            }
            return lues;
        }

        static DevisDePaix Devis(Dictionary<string, object> r)
        {
            var d = new DevisDePaix { Maison = Texte(r, "maison"), Cible = Texte(r, "cible"), Refus = TexteOuNul(r, "refus"), TreveAnnees = Nul(r, "termes") ? 0 : ServiceLocal.Entier(Objet(r, "termes"), "termes.treve_annees", 0) };
            if (Nul(r, "avis")) return d;
            var a = Objet(r, "avis"); d.Accepte = Vrai(a, "avis.accepte"); d.Total = Nombre(a, "avis.total");
            foreach (var (o, c) in Objets(a, "avis.raisons")) d.Raisons.Add(new RaisonDePaix { Texte = Texte(o, c + ".texte"), Points = Nombre(o, c + ".points") });
            return d;
        }

        static (string cause, string texte) Raison(Dictionary<string, object> o, string chemin) { if (Nul(o, chemin)) return (null, null); var r = Objet(o, chemin); return (Texte(r, chemin + ".nom"), Texte(r, chemin + ".texte")); }
        static DateDuMonde Jour(Dictionary<string, object> o, string chemin) { var d = Objet(o, chemin); return new DateDuMonde(ServiceLocal.Entier(d, chemin + ".annee", 1), ServiceLocal.Entier(d, chemin + ".jour_de_l_annee", 1)); }
        static PartDePaix Cede(Dictionary<string, object> o, string chemin) { var p = Objet(o, chemin); return new PartDePaix { Terres = Lots(p, chemin + ".terres"), GrainKg = Kilos(p, chemin + ".grain_kg"), Hommage = Vrai(p, chemin + ".hommage") }; }
    }
}
