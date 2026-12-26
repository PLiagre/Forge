using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Montagne
{
    // Le livre de la ville, en cinq pages : ses métiers, sa halle, son grain, son plan, ses consignes. Une ligne suivie mène la vue à son lieu, et
    // chaque clic de plus au suivant. Une consigne part au monde ; le livre ne la montre donnée que quand le monde l'a prise.
    public sealed class LivreDeLaCite : MonoBehaviour
    {
        public const string TITRE = "Le livre de la ville", METIERS = "Les métiers", HALLE = "La halle", GRAIN = "Le grain", PLAN = "Le plan", CONSIGNES = "Les consignes";
        public const float LARGEUR = 760;
        const float MARGE = 24, HAUT = 88, ECART = 10, PLACE = LARGEUR - 2 * MARGE; const int NOTE = 16, METIERS_PAR_RANGEE = 4;
        const float AUTOUR = 9; // le rayon du trait qui montre un lieu sans murs à lui, en mètres
        static readonly TimeSpan DELAI = TimeSpan.FromSeconds(10);

        public bool Ouvert => feuillet != null && feuillet.gameObject.activeSelf;
        public string Page { get; private set; } = METIERS;
        public LivreLu Lu { get; private set; }     // nul avant la première lecture
        public string Absence { get; private set; } // pourquoi il ne se lit pas ; nul tant que tout va bien
        // Vrai quand le livre montré est celui du jour et qu'aucune consigne n'est en chemin.
        public bool AJour => Lu != null && lecture == null && depot == null && aDeposer.Count == 0 && !perime && Lu.Tick >= cite.Etat.Tick;
        public string Texte => string.Join("\n", feuillet.GetComponentsInChildren<Text>().Select(t => t.text)); // ce qui s'en voit

        CiteDeMontagne cite; PosteDeLaCite poste; RectTransform feuillet, barre, toile, commandes, bourg; Text date, avis, garde;
        readonly Dictionary<string, Button> onglets = new Dictionary<string, Button>(), premiers = new Dictionary<string, Button>(), confies = new Dictionary<string, Button>(); readonly Dictionary<long, Button> reserves = new Dictionary<long, Button>();
        readonly Dictionary<string, PageDeRegistre> pages = new Dictionary<string, PageDeRegistre>(); readonly Dictionary<string, Dictionary<string, List<LieuDuLivre>>> lieux = new Dictionary<string, Dictionary<string, List<LieuDuLivre>>>();
        Task<Lecture<LivreLu>> lecture; Task<RecuIntention> depot; readonly Queue<string> aDeposer = new Queue<string>(); List<string> demandes; string reponse, suivie; float prochaine; bool perime; int rang;

        // `bourg` : le feuillet dont il prend la place ; `barre` : celle qu'il ne couvre pas.
        public void Preparer(CiteDeMontagne cite, PosteDeLaCite poste, RectTransform bourg, RectTransform barre)
        {
            this.cite = cite; this.poste = poste; this.bourg = bourg; this.barre = barre; toile = (RectTransform)poste.Toile.transform; feuillet = SocleInterface.Panneau(toile, TITRE, MARGE, MARGE, LARGEUR, 600);
            date = SocleInterface.Texte(feuillet, "", LARGEUR / 2, 38, LARGEUR / 2 - 2 * MARGE - SocleInterface.HauteurCommande, NOTE); date.name = "Date du livre"; date.alignment = TextAnchor.UpperRight; date.color = SocleInterface.Couleur("secondaire"); SocleInterface.Croix(feuillet, Fermer, "Ferme le livre.");
            var phrases = new[] { (METIERS, "Qui travaille à quoi, et ce qui les arrête."), (HALLE, "Ce qui attend, ce qui entre et ce qui sort ; ce qui manque, et pourquoi."), (GRAIN, "Le grain des habitants et celui du maître."), (PLAN, "Ce que valent ses eaux et ses places ; ce que le feu et la fièvre lui ont pris."), (CONSIGNES, "Ce que vous voulez quand vous n'y êtes pas.") };
            float large = (PLACE - (phrases.Length - 1) * ECART) / phrases.Length; for (int k = 0; k < phrases.Length; k++) { string page = phrases[k].Item1; onglets[page] = SocleInterface.Commande(feuillet, page, MARGE + k * (large + ECART), HAUT, large, () => Montrer(page), phrases[k].Item2); }
            PageDeRegistre Page_(string nom, float[] colonnes) => pages[nom] = PageDeRegistre.Poser(feuillet, "Page " + nom, MARGE, Sous, PLACE, 100, colonnes, cle => Suivre(nom, cle));
            Page_(METIERS, MotsDuLivre.COLONNES_DES_METIERS); Page_(HALLE, MotsDuLivre.COLONNES_DE_LA_HALLE); Page_(GRAIN, MotsDuLivre.COLONNES_DU_GRAIN); Page_(PLAN, MotsDuLivre.COLONNES_DU_PLAN); Page_(CONSIGNES, MotsDuLivre.COLONNES_DES_GESTES);
            avis = SocleInterface.Texte(feuillet, "", MARGE, Sous, PLACE, NOTE); avis.name = "Avis"; avis.color = SocleInterface.Couleur("secondaire");
            foreach (var t in feuillet.GetComponentsInChildren<Text>(true)) t.supportRichText = false; feuillet.gameObject.SetActive(false);
        }
        static float Sous => HAUT + SocleInterface.HauteurCommande + ECART;

        // ---------- Ouvrir et fermer ----------

        public void Basculer() { if (Ouvert) Fermer(); else Ouvrir(); }
        public void Ouvrir(string page = null) { if (feuillet == null) return; poste.Vues.Fermer(); feuillet.gameObject.SetActive(true); bourg.gameObject.SetActive(false); poste.Habitants.Fermer(); prochaine = 0; Etendre(); Montrer(page ?? Page); }
        public void Fermer() { if (!Ouvert) return; feuillet.gameObject.SetActive(false); bourg.gameObject.SetActive(true); foreach (var p in pages.Values) p.Oublier(); suivie = null; if (poste.Travaux.Cible == null) poste.Plan.Choisir(null); }

        public void Montrer(string page)
        {
            Page = page; foreach (var o in onglets) SocleInterface.Enfoncer(o.Value, o.Key == page); foreach (var p in pages) p.Value.gameObject.SetActive(p.Key == page && Lu != null); if (commandes != null) commandes.gameObject.SetActive(page == CONSIGNES); reponse = null; Aviser();
        }

        // La page va jusqu'à la barre des commandes, quelle que soit la hauteur de l'écran.
        void Etendre()
        {
            float haut = Mathf.Floor(toile.rect.height - barre.anchoredPosition.y - barre.rect.height - 2 * MARGE); if (Mathf.Approximately(haut, feuillet.rect.height)) return; feuillet.SetSizeWithCurrentAnchors(RectTransform.Axis.Vertical, haut);
            foreach (var p in pages) p.Value.Hauteur = haut + ((RectTransform)p.Value.transform).anchoredPosition.y - MARGE;
        }

        void Update() { if (!Ouvert || cite == null || cite.Etat == null) return; Etendre(); Repondre(); Lire(); }

        // ---------- Ce que dit le monde ----------

        // Le livre se relit chaque jour du monde et après chaque consigne, deux fois par seconde au plus.
        void Lire()
        {
            if (lecture != null)
            {
                if (!lecture.IsCompleted) return; var fini = lecture; lecture = null; var l = fini.IsFaulted ? Lecture<LivreLu>.Absent("livre : " + fini.Exception.GetBaseException().Message) : fini.Result;
                Absence = l.Absence; if (l.Presente) { Lu = l.Donnees; demandes = null; Ecrire(); } else { if (!perime) prochaine = Time.realtimeSinceStartup + 2; Debug.LogWarning("LIVRE : " + Absence, this); } Aviser(); return;
            }
            if (depot != null || aDeposer.Count > 0 || Time.realtimeSinceStartup < prochaine || Lu != null && Absence == null && !perime && Lu.Tick >= cite.Etat.Tick) return;
            perime = false; prochaine = Time.realtimeSinceStartup + 0.5f; int port = cite.port; long cellule = cite.cellule; lecture = Task.Run(() => { using (var client = new ClientLivre(port, DELAI)) return client.Lire(cellule); });
        }

        void Ecrire()
        {
            if (commandes == null) Monter(); date.text = Lu.Nom + ", " + TexteDuMonde.Date(Lu.Date); Remplir(METIERS, MotsDuLivre.DesMetiers(Lu)); Remplir(HALLE, MotsDuLivre.DeLaHalle(Lu)); Remplir(GRAIN, MotsDuLivre.DuGrain(Lu)); Remplir(PLAN, MotsDuLivre.DuPlan(Lu)); Remplir(CONSIGNES, MotsDuLivre.DesGestes(Lu, cite.Etat));
            foreach (var p in pages) p.Value.gameObject.SetActive(p.Key == Page);
            foreach (var b in premiers) SocleInterface.Enfoncer(b.Value, b.Key == Lu.DAbord.Voulu); foreach (var b in reserves) SocleInterface.Enfoncer(b.Value, b.Key == Lu.Reserve.Voulu); foreach (var b in confies) SocleInterface.Enfoncer(b.Value, Lu.Syndics.Voulu.Contains(b.Key));
            foreach (var b in premiers.Values.Concat(reserves.Values).Concat(confies.Values)) b.interactable = Maitre;
            garde.text = char.ToUpperInvariant(Lu.Reserve.Dit[0]) + Lu.Reserve.Dit.Substring(1) + ". " + (Lu.Reserve.Kg > 0 ? "Elle fait " + MotsDuLivre.Peser(Lu.Reserve.Kg) + " ; le" : "Le") + " grenier en garde " + MotsDuLivre.Peser(Lu.Grenier.StockKg) + ".";
        }
        void Remplir(string page, List<LigneDite> dites) { pages[page].Ecrire(dites.ConvertAll(d => d.Ligne)); lieux[page] = dites.Where(d => d.Ligne.Phrase != null).ToDictionary(d => d.Ligne.Cle, d => d.Lieux); }

        // ---------- Les consignes ----------

        bool Maitre => cite.Etat.Joueur != null && cite.Etat.Joueur == cite.Etat.Maitre;

        // Les commandes des trois consignes, d'après les choix que le monde sert ; ce que la ville a fait seule se lit dessous.
        void Monter()
        {
            commandes = new GameObject("Consignes", typeof(RectTransform)).GetComponent<RectTransform>(); commandes.SetParent(feuillet, false); commandes.anchorMin = commandes.anchorMax = commandes.pivot = new Vector2(0, 1); commandes.anchoredPosition = Vector2.zero; commandes.sizeDelta = Vector2.zero; float y = Sous + 26;
            Text Note(string dit) { var t = SocleInterface.Texte(commandes, dit, MARGE, y, PLACE, NOTE); t.color = SocleInterface.Couleur("secondaire"); t.supportRichText = false; y += 26; return t; }
            void Titre(string titre) { y += SocleInterface.Intertitre(commandes, titre, MARGE, y, PLACE) + 5; }
            void Ranger<T>(IReadOnlyList<(T valeur, string nom, string phrase)> choix, int parRangee, Dictionary<T, Button> boutons, Action<T> donner)
            {
                float large = (PLACE - (parRangee - 1) * ECART) / parRangee; for (int k = 0; k < choix.Count; k++) { T valeur = choix[k].valeur; boutons[valeur] = SocleInterface.Commande(commandes, choix[k].nom, MARGE + k % parRangee * (large + ECART), y + k / parRangee * (SocleInterface.HauteurCommande + ECART), large, () => donner(valeur), choix[k].phrase); }
                y += (choix.Count + parRangee - 1) / parRangee * (SocleInterface.HauteurCommande + ECART) + 8;
            }
            Titre(Lu.DAbord.Nom); Note(char.ToUpperInvariant(Lu.DAbord.Dit[0]) + Lu.DAbord.Dit.Substring(1) + ".");
            Ranger(Lu.DAbord.Choix.ConvertAll(c => (c.valeur, c.nom, c.valeur == "" ? "Laisse chaque métier à ses gens." : "Sert d'abord les ateliers de ce métier, et ceux qui lui font sa matière.")), METIERS_PAR_RANGEE, premiers, v => Donner(ClientLivre.ServirDAbord(cite.Etat.Joueur, cite.cellule, v)));
            Titre(Lu.Reserve.Nom); garde = Note(""); Ranger(Lu.Reserve.Choix.ConvertAll(j => (j, j == 0 ? "Aucune" : TexteDuMonde.Jours(j), j == 0 ? "Les chantiers prennent tout le grain qu'il leur faut." : "Garde au grenier de quoi nourrir le bourg tout ce temps.")), Lu.Reserve.Choix.Count, reserves, v => Donner(ClientLivre.Garder(cite.Etat.Joueur, cite.cellule, v)));
            Titre("Ce que les syndics font sans vous"); Ranger(Lu.Syndics.Choix.ConvertAll(c => (c.valeur, c.nom, char.ToUpperInvariant(c.dit[0]) + c.dit.Substring(1) + ".")), 2, confies, Confier);
            commandes.gameObject.SetActive(Page == CONSIGNES); var gestes = (RectTransform)pages[CONSIGNES].transform; gestes.anchoredPosition = new Vector2(MARGE, -y); pages[CONSIGNES].Hauteur = feuillet.rect.height - y - MARGE;
        }

        // Confie un soin de plus aux syndics, ou le leur retire. Deux clics de suite s'ajoutent : le second part de ce que le premier a demandé.
        void Confier(string soin) { var tenus = demandes ?? Lu.Syndics.Voulu; demandes = Lu.Syndics.Choix.Select(c => c.valeur).Where(v => tenus.Contains(v) != (v == soin)).ToList(); Donner(ClientLivre.Confier(cite.Etat.Joueur, cite.cellule, demandes)); }
        void Donner(string consigne) { if (!Maitre) return; reponse = null; aDeposer.Enqueue(consigne); }

        void Repondre()
        {
            if (depot != null && depot.IsCompleted)
            {
                var fini = depot; depot = null; perime = true; if (fini.IsFaulted || !fini.Result.Presente) reponse = "Le monde ne répond pas."; else if (!fini.Result.Acceptee) { reponse = TexteDuMonde.Refus("Le monde refuse cette consigne : " + fini.Result.Erreur) ?? "Le monde refuse cette consigne."; demandes = null; } Aviser();
            }
            if (depot != null || aDeposer.Count == 0) return; string geste = aDeposer.Dequeue(); int port = cite.port; depot = Task.Run(() => { using (var client = new ClientIntention(port, DELAI)) return client.Deposer(geste); });
        }

        // La ligne sous les onglets : pourquoi rien ne se lit ; à la page des consignes, à qui la ville obéit, et depuis quand.
        void Aviser()
        {
            string dit = Lu == null ? Absence == null ? "Le livre attend le monde." : TexteDuMonde.Absence(Absence) : Page != CONSIGNES ? null : reponse ?? (Absence != null ? "Ce livre ne suit plus le monde. " + TexteDuMonde.Absence(Absence)
                : cite.Etat.Joueur == null ? "Choisissez d'abord une terre, depuis la carte." : !Maitre ? "Cette ville a un autre maître : c'est lui qu'elle suit."
                : Lu.DAbord.Demain != null || Lu.Reserve.Demain >= 0 || Lu.Syndics.Demain != null ? "Votre consigne vaudra au jour suivant." + (cite.Suspendu ? " Le temps est suspendu : Espace le reprend." : "") : "Une consigne se donne une fois, et tient jusqu'à la suivante.");
            avis.gameObject.SetActive(dit != null); if (dit != null) { avis.text = dit; avis.color = SocleInterface.Couleur(reponse != null || Absence != null ? "alerte" : "secondaire"); }
        }

        // ---------- Où mène une ligne ----------

        void Suivre(string page, string cle)
        {
            var ou = lieux[page][cle]; rang = cle == suivie ? (rang + 1) % ou.Count : 0; suivie = cle; poste.Montrer(Traits(ou[rang]));
        }

        // Ce qui montre un lieu au sol : le lot et sa maison, l'enceinte du château, ou un rond autour d'un point.
        List<Vector2[]> Traits(LieuDuLivre l)
        {
            if (l.Lot >= 0) return cite.Contours(ClientCite.MAISON, l.Lot);
            if (l.Nom == cite.Site.NomDeLaForteresse) { var cour = cite.Site.Terrasses.Find(t => t.Niveau == cite.Site.NiveauDeLaForteresse); if (cour != null) return new List<Vector2[]> { cour.Contour.Append(cour.Contour[0]).ToArray() }; }
            const int COTES = 32; return new List<Vector2[]> { Enumerable.Range(0, COTES + 1).Select(k => l.Ou + new Vector2(Mathf.Cos(k * 2 * Mathf.PI / COTES), Mathf.Sin(k * 2 * Mathf.PI / COTES)) * AUTOUR).ToArray() };
        }
    }
}
