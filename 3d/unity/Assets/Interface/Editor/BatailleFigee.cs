using System;
using System.Collections.Generic;
using System.Linq;
using Forge.Pont;

namespace Forge.Interface.Editor
{
    // Un moment de guerre tel que le vrai service l'a rendu (`batailles-savoie.json`), posé au jour de la partie figée : ses guerres, ses sièges, ses batailles, ses alertes et ses
    // ordres y prennent la place des siens. La Savoie s'y bat en rase campagne, assiège et assaille Lyon, ou défend Chambéry.
    public static class BatailleFigee
    {
        public const long LYON = 10424; public const string SEIGNEUR_DE_LYON = "plausible-10424-0"; const long JOURS = 365;
        static Dictionary<string, object> O(object v) => (Dictionary<string, object>)v;
        static IEnumerable<Dictionary<string, object>> L(object v) => ((List<object>)v).Select(O);
        public static Dictionary<string, object> Moment(string nom) => O(PartieFigee.Document("batailles-savoie")[nom]);

        // La lecture de la partie à ce moment ; `changer` retouche le moment avant.
        public static LecturePartie Partie(string moment, Action<Dictionary<string, object>> changer = null) { var m = Moment(moment); changer?.Invoke(m); var partie = PartieFigee.Lecture(d => Poser(d, m), O(m["alertes"]), PartieFigee.Flux); partie.Service = Service(m); return partie; }
        public static EtatDuPays Etat(string moment, Action<Dictionary<string, object>> changer = null) { var etat = new EtatDuPays { LireLeNom = PartieFigee.NomDuLieu }; etat.Lire(PartieFigee.Lire(Partie(moment, changer)), PartieFigee.Carte(), Armees(moment)); return etat; }

        // Les armées du monde à ce moment, telles que la carte les lit.
        public static GuerresLues Armees(string moment) { var servies = O(PartieFigee.Document("partie-savoie")["guerres"]); servies["armees"] = O(Moment(moment)["guerres"])["armees"]; var lues = ClientGuerre.RelireGuerres(PartieFigee.Ecrire(servies)); return lues.Presente ? lues.Donnees : throw new InvalidOperationException(lues.Absence); }

        static void Poser(Dictionary<string, object> partie, Dictionary<string, object> m)
        {
            var de = O(partie["guerres"]); var g = O(m["guerres"]); var alertes = O(m["alertes"]); double ecart = (double)de["tick"] - (double)g["tick"];
            // Un jour du monde, ou une date, reculé d'autant que le moment.
            void Avancer(Dictionary<string, object> o, string cle)
            {
                if (o[cle] is double tick) o[cle] = tick + ecart; else if (o[cle] is Dictionary<string, object> date) { double jours = (double)date["annee"] * JOURS + (double)date["jour_de_l_annee"] - 1 + ecart; date["annee"] = Math.Floor(jours / JOURS); date["jour_de_l_annee"] = jours % JOURS + 1; }
            }
            foreach (var x in L(g["guerres"])) { Avancer(x, "debut"); Avancer(x, "derniere_avancee"); Avancer(x, "s_epuise_le"); } foreach (var x in L(g["sieges"])) { Avancer(x, "debut"); Avancer(O(x["travaux"]), "dernier_assaut"); } foreach (var x in L(g["batailles"])) { Avancer(x, "tick"); Avancer(x, "date"); }
            foreach (var c in L(alertes["alertes"]).SelectMany(a => L(a["cas"]))) Avancer(c, "depuis"); foreach (var x in L(alertes["nouvelles"])) { Avancer(x, "tick"); Avancer(x, "date"); }
            foreach (string cle in new[] { "guerres", "sieges", "batailles" }) de[cle] = g[cle]; Dater(alertes); if (m.ContainsKey("ordres")) { Dater(O(m["ordres"])); partie["ordres"] = m["ordres"]; } void Dater(Dictionary<string, object> o) { o["tick"] = de["tick"]; o["date"] = de["date"]; }
        }

        // Ce que le service répond à ce moment : le lieu, les maisons et leurs chefs, le prix des murs. Il accepte tout, et ne livre aucune bataille.
        static ServiceDesEcrans Service(Dictionary<string, object> m)
        {
            Lecture<T> Rendre<T>(string cle, Func<object, Lecture<T>> lire) where T : class => m.TryGetValue(cle, out var brut) && brut != null ? lire(brut) : Lecture<T>.Absent(cle + " : rien de figé");
            return new ServiceDesEcrans
            {
                Lieu = _ => Rendre("lieu", x => { var l = O(x); return Lecture<LieuDeBataille>.De(new LieuDeBataille { Saison = (string)l["saison"], Sol = (string)l["sol"], Relief = (string)l["relief"], LargeurDeLEau = l["eau"] == null ? 0 : (float)(double)O(l["eau"])["largeur_m"], Bois = ((List<object>)l["bois"]).Count, Hauteurs = ((List<object>)l["collines"]).Count }); }),
                Maison = id => Rendre("maisons", x => O(x).TryGetValue(id, out var m2) ? Lecture<MaisonLue>.De(new MaisonLue(id, (string)O(m2)["nom"], new SiegeDeMaison(null, null, null, null), new LieuTenu[0], new Dictionary<string, string>(), (string)O(m2)["chef"])) : Lecture<MaisonLue>.Absent(id + " : rien de figé")), Reparation = (cellule, maison) => Rendre("devis", x => ClientCite.RelireUnDevis(PartieFigee.Ecrire(x))),
                Page = (_, nom, sujet) => PartieFigee.Page(nom, sujet), Deposer = _ => RecuIntention.AccepteeAu(0), Entrer = _ => true, Achever = _ => Lecture<BatailleLue>.Absent("rien de figé"),
            };
        }
    }
}
