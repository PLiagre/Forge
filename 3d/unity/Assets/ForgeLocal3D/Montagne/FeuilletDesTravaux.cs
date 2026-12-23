using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Montagne
{
    // Le feuillet des travaux : ce que le joueur a choisi — une parcelle libre, une maison, le château, les murs —, ce que le monde en
    // dit, et le geste qui l'ordonne. Le coût, la durée, l'effet et le refus viennent du devis que rend le service ; l'ordre part au
    // monde, et le décor attend qu'il l'ait accepté.
    public sealed class FeuilletDesTravaux : MonoBehaviour
    {
        public const string TITRE = "Les travaux", CHATEAU = "Le château", MURS = "Les murs", BATIR = "Bâtir", AMELIORER = "Améliorer", AGRANDIR = "Agrandir";
        public const string INVITE = "Cliquez une parcelle libre pour y bâtir, une maison pour l'améliorer, le château ou les murs pour les agrandir.";
        const float LARGEUR = 560, MARGE = 24, HAUT = 88, ECART = 12;
        const float SITUATION = 58, DETAIL = 330, ATELIER = 90; // la place gardée à ce qu'est la cible, à son devis, et à l'atelier prévu : les commandes ne bougent pas quand ils arrivent
        const int PAR_RANGEE = 3; // les usages d'une maison neuve, côte à côte
        static readonly string[] D_ABORD = { "logis", "echoppe", "etable" }; // les maisons de tous d'abord, puis les ateliers, dans l'ordre du monde
        static readonly TimeSpan DELAI = TimeSpan.FromSeconds(10);

        public (string ouvrage, int lot)? Cible { get; private set; }
        public string Usage { get; private set; }         // ce qu'on ferait d'une maison neuve
        public DevisDeChantier Devis { get; private set; } // nul tant que le monde n'a pas répondu pour cette cible
        public string Texte => tete.text + "\n" + texte.text;
        public Button Ordonner { get; private set; }
        public bool Pret => Ordonner.gameObject.activeSelf && Ordonner.interactable;

        CiteDeMontagne cite; PosteDeLaCite poste; RectTransform feuillet; Text tete, texte, mot; Button chateau, murs; readonly Dictionary<string, Button> usages = new Dictionary<string, Button>(); readonly Dictionary<Button, ColorBlock> couleurs = new Dictionary<Button, ColorBlock>();
        Task<Lecture<DevisDeChantier>> lecture; Task<RecuIntention> depot; string demandee, lue, absence, reponse; float prochaine; bool mis;

        public void Preparer(CiteDeMontagne cite, PosteDeLaCite poste)
        {
            this.cite = cite; this.poste = poste; feuillet = SocleInterface.Panneau(poste.Toile.transform, TITRE, 0, 0, LARGEUR, 200); feuillet.anchorMin = feuillet.anchorMax = feuillet.pivot = new Vector2(1, 1); feuillet.anchoredPosition = new Vector2(-MARGE, -MARGE);
            tete = SocleInterface.Texte(feuillet, "", MARGE, HAUT, LARGEUR - 2 * MARGE); tete.name = "Ce qu'on a choisi"; texte = SocleInterface.Texte(feuillet, "", MARGE, HAUT, LARGEUR - 2 * MARGE); texte.name = "Texte des travaux";
            Button Commande(string nom, float largeur, Action action, string phrase)
            {
                var b = SocleInterface.Commande(feuillet, nom, 0, 0, action, phrase: phrase); var r = (RectTransform)b.transform; r.sizeDelta = new Vector2(largeur, r.sizeDelta.y); mot = b.GetComponentInChildren<Text>(true); mot.rectTransform.sizeDelta = r.sizeDelta; couleurs[b] = b.colors; return b;
            }
            float tiers = (LARGEUR - 2 * MARGE - (PAR_RANGEE - 1) * ECART) / PAR_RANGEE;
            foreach (var u in cite.Etat.Usages.OrderBy(u => (uint)Array.IndexOf(D_ABORD, u.Key))) { string usage = u.Key; usages[usage] = Commande(u.Value, tiers, () => { Usage = usage; }, "Choisit ce qu'on fera de la maison neuve."); }
            chateau = Commande(CHATEAU, (LARGEUR - 2 * MARGE - ECART) / 2, () => Montrer((ClientCite.FORTERESSE, -1)), "Montre ce que coûterait la prochaine étape du château."); murs = Commande(MURS, (LARGEUR - 2 * MARGE - ECART) / 2, () => Montrer((ClientCite.ENCEINTE, -1)), "Montre ce que coûterait la prochaine étape des murs.");
            Ordonner = Commande(BATIR, LARGEUR - 2 * MARGE, Deposer, "Dépose l'ordre : le monde ouvre le chantier au jour suivant."); mot = Ordonner.GetComponentInChildren<Text>(true);
            SocleInterface.Croix(feuillet, () => { if (Cible != null) Viser(null); else if (poste.Construit) poste.Construire(); }, "Ferme ce feuillet.");
            foreach (var t in feuillet.GetComponentsInChildren<Text>(true)) t.supportRichText = false;
            feuillet.gameObject.SetActive(false);
        }

        // Choisit ce qu'on veut bâtir ou agrandir ; nul : plus rien.
        public void Viser((string ouvrage, int lot)? cible)
        {
            if (Equals(Cible, cible)) return; Cible = cible; Devis = null; demandee = lue = absence = reponse = null; prochaine = 0; mis = false;
            if (cible is (ClientCite.MAISON, int lot)) Usage = cite.MaisonSur(lot) == null ? cite.Site.Lots[lot].Usage : null;
            poste.Plan.Choisir(cible == null ? null : cite.Contours(cible.Value.ouvrage, cible.Value.lot));
        }

        // Choisit un ouvrage par son nom : il peut être hors de vue, la caméra va le chercher.
        void Montrer((string ouvrage, int lot) cible) { Viser(cible); poste.Cadrer(cite.Contours(cible.ouvrage, cible.lot)); }

        ChantierLu Chantier => Cible == null ? null : cite.Chantiers.FirstOrDefault(c => (c.Ouvrage, c.Lot) == Cible.Value);
        bool Promis => Cible != null && cite.Promis(Cible.Value.ouvrage, Cible.Value.lot);
        bool Neuve => Cible != null && Cible.Value.ouvrage == ClientCite.MAISON && cite.MaisonSur(Cible.Value.lot) == null;

        void Update()
        {
            if (cite == null || cite.Etat == null) return;
            bool montre = Cible != null || poste.Construit; if (feuillet.gameObject.activeSelf != montre) feuillet.gameObject.SetActive(montre); if (!montre) return;
            Lire(); Repondre(); Ecrire();
        }

        // Le devis se relit quand la cible, l'usage ou le jour change, deux fois par seconde au plus.
        void Lire()
        {
            if (lecture != null && lecture.IsCompleted)
            {
                var fini = lecture; lecture = null; var l = fini.IsFaulted ? Lecture<DevisDeChantier>.Absent("devis : " + fini.Exception.GetBaseException().Message) : fini.Result; if (demandee == Demande()) { lue = demandee; Devis = l.Donnees; absence = l.Absence; }
            }
            string voulue = Demande(); if (voulue == null || lecture != null || voulue == lue || Time.realtimeSinceStartup < prochaine) return;
            var (ouvrage, lot) = Cible.Value; string usage = Neuve ? Usage : null, maison = cite.Etat.Joueur; int port = cite.port; long cellule = cite.cellule; demandee = voulue; prochaine = Time.realtimeSinceStartup + 0.5f;
            lecture = Task.Run(() => { using (var client = new ClientCite(port, DELAI)) return client.Deviser(cellule, maison, ouvrage, lot, usage); });
        }
        // Ce qu'il faut demander au monde ; nul s'il n'y a rien à chiffrer.
        string Demande() => Cible == null || cite.Etat.Joueur == null || cite.Etat.Joueur != cite.Etat.Maitre || Chantier != null || Promis ? null : cite.Etat.Tick + " " + Cible.Value.ouvrage + " " + Cible.Value.lot + " " + (Neuve ? Usage : "");

        void Deposer()
        {
            if (!Pret || depot != null) return; var (ouvrage, lot) = Cible.Value; string maison = cite.Etat.Joueur; long cellule = cite.cellule; int port = cite.port;
            string geste = ouvrage != ClientCite.MAISON ? ClientCite.Agrandir(maison, cellule, ouvrage) : Neuve ? ClientCite.Batir(maison, cellule, lot, Usage) : ClientCite.Ameliorer(maison, cellule, lot);
            reponse = null; depot = Task.Run(() => { using (var client = new ClientIntention(port, DELAI)) return client.Deposer(geste); });
        }
        void Repondre()
        {
            if (depot == null || !depot.IsCompleted) return; var fini = depot; depot = null;
            if (fini.IsFaulted) reponse = "Le monde ne répond pas."; else if (!fini.Result.Presente) reponse = "Le monde ne répond pas."; else if (!fini.Result.Acceptee) reponse = Refus(fini.Result.Erreur); else { lue = null; cite.Relire(); }
        }

        void Ecrire()
        {
            var c = Chantier; string ici = Cible == null ? "" : c != null ? Nommer(c) + "\nEn chantier" : Situer(), dit;
            if (Cible == null) dit = INVITE + DireLesChantiers(cite.Chantiers.ToList());
            else if (c != null) dit = DireLeChantier(c);
            else
            {
                if (Promis) dit = "Le chantier s'ouvre au jour suivant." + (cite.Suspendu ? " Le temps est suspendu : Espace le reprend." : "");
                else if (cite.Etat.Joueur == null) dit = "Choisissez d'abord une terre, depuis la carte."; else if (cite.Etat.Joueur != cite.Etat.Maitre) dit = "Cette ville a un autre maître : on n'y bâtit pas sans lui.";
                else if (absence != null) dit = TexteDuMonde.Absence(absence); else if (Devis == null) dit = "Le monde fait le compte…";
                else dit = DireLeDevis(Devis);
                if (reponse != null) dit += "\n\n" + reponse;
            }
            bool neuve = Neuve && c == null && !Promis, choix = Cible == null, ordre = Cible != null && c == null && !Promis && Devis != null; if (Devis != null && Neuve && Devis.Usage != null && Devis.Usage != Usage) ordre = false; // le devis d'un autre usage : le bon arrive
            string nom = Cible == null || Cible.Value.ouvrage != ClientCite.MAISON ? AGRANDIR : Neuve ? BATIR : AMELIORER;
            if (tete.text != ici || texte.text != dit || !mis || Ordonner.gameObject.activeSelf != ordre || chateau.gameObject.activeSelf != choix) { tete.text = ici; texte.text = dit; Disposer(neuve, choix, ordre); mis = true; }
            if (mot.text != nom) mot.text = nom; bool prete = ordre && Devis.Refus == null && depot == null; if (Ordonner.interactable != prete) Ordonner.interactable = prete;
            foreach (var u in usages) { var k = couleurs[u.Value]; if (u.Key == Usage) k.normalColor = k.highlightedColor = k.selectedColor = k.pressedColor; if (u.Value.colors != k) u.Value.colors = k; }
        }

        // De haut en bas : ce qu'on a choisi, ce qu'on en ferait, ce que le monde en dit, l'ordre.
        void Disposer(bool neuve, bool choix, bool ordre)
        {
            float y = HAUT, x = MARGE; void Poser(Button b, bool la, float ou) { b.gameObject.SetActive(la); ((RectTransform)b.transform).anchoredPosition = new Vector2(ou, -y); }
            if (!choix) y += SITUATION; int k = 0;
            foreach (var b in usages.Values)
            {
                Poser(b, neuve, x); x += ((RectTransform)b.transform).sizeDelta.x + ECART;
                if (++k % PAR_RANGEE == 0 || k == usages.Count) { x = MARGE; if (neuve) y += SocleInterface.HauteurCommande + ECART; }
            }
            float haut = Mathf.Ceil(texte.preferredHeight * 1.1f) + 2; texte.rectTransform.anchoredPosition = new Vector2(MARGE, -y); texte.rectTransform.SetSizeWithCurrentAnchors(RectTransform.Axis.Vertical, haut); y += Mathf.Max(haut, choix ? 0 : DETAIL + (neuve ? ATELIER : 0)) + ECART;
            Poser(chateau, choix, MARGE); Poser(murs, choix, MARGE + ((RectTransform)chateau.transform).sizeDelta.x + ECART); Poser(Ordonner, ordre, MARGE); if (choix || ordre) y += SocleInterface.HauteurCommande + ECART;
            feuillet.SetSizeWithCurrentAnchors(RectTransform.Axis.Vertical, y + MARGE - ECART);
        }

        // ---------- Les mots ----------

        // Ce qu'est la cible aujourd'hui.
        string Situer()
        {
            var (ouvrage, lot) = Cible.Value; var s = cite.Site;
            if (ouvrage == ClientCite.FORTERESSE) return cite.EtapeDeLaForteresse > 0 ? s.NomDeLaForteresse + "\n" + s.EtapesDeLaForteresse[cite.EtapeDeLaForteresse - 1] : s.NomDeLaForteresse;
            if (ouvrage == ClientCite.ENCEINTE) return cite.EtapeDeLEnceinte > 0 ? "Les murs du bourg\n" + s.Enceintes[cite.EtapeDeLEnceinte - 1].Nom : "Un bourg sans murs";
            var l = cite.MaisonSur(lot); string ici = Quartier(s.Lots[lot].Quartier), foyers = s.Lots[lot].Foyers > 1 ? TexteDuMonde.Nombre(s.Lots[lot].Foyers) + " foyers" : "1 foyer";
            return l == null ? "Parcelle libre, " + ici + "\nPlace pour " + foyers : Nommer(l.Niveau, l.Usage) + ", " + ici + "\nLogement de " + foyers;
        }
        public static string Quartier(string q) => q == "terrasse" ? "sous le château" : q == "faubourg" ? "au faubourg" : q == "village" ? "au village" : "dans le bourg";
        public static string Nommer(CiteLue c, int niveau, string usage) => c.Niveaux[niveau - 1] + ", " + c.Usages[usage].ToLowerInvariant();
        string Nommer(int niveau, string usage) => Nommer(cite.Etat, niveau, usage);
        string Nommer(ChantierLu c) => c.Ouvrage == ClientCite.FORTERESSE ? cite.Site.EtapesDeLaForteresse[c.Vers - 1] : c.Ouvrage == ClientCite.ENCEINTE ? cite.Site.Enceintes[c.Vers - 1].Nom : Nommer(c.Vers, c.Usage);

        // Un devis pour le joueur : ce qu'on bâtirait, ce que ça change, ce que ça coûte, et le refus s'il y en a un.
        public static string DireLeDevis(DevisDeChantier d)
        {
            if (!d.Chiffre) return Refus(d.Refus);
            var s = new StringBuilder(d.Nom).Append(" : ").Append(d.Dit).Append(".\n");
            foreach (var e in d.Effets) s.Append("\n").Append(e.GrandeurDite).Append(" : ").Append(TexteDuMonde.Pourcentage(e.Valeur));
            s.Append("\nDurée : ").Append(TexteDuMonde.Jours(d.Jours)).Append(", ").Append(TexteDuMonde.Nombre(d.BrasParJour)).Append(" bras par jour");
            s.Append("\nGrain des journées : ").Append(TexteDuMonde.Masse(d.GrainKg)); if (d.AvanceKg < d.GrainKg) s.Append(", dont ").Append(TexteDuMonde.Masse(d.AvanceKg)).Append(" au grenier pour commencer");
            s.Append("\nBois à abattre : ").Append(TexteDuMonde.Masse(d.BoisKg)); if (d.PlanchesKg > 0) s.Append("\nPlanches de la halle : ").Append(TexteDuMonde.Masse(d.PlanchesKg)); s.Append("\nPierre à tirer : ").Append(TexteDuMonde.Masse(d.PierreKg));
            if (d.Atelier != null) s.Append("\n\n").Append(DireLAtelier(d.Atelier));
            return d.Refus == null ? s.ToString() : s.Append("\n\n").Append(Refus(d.Refus)).ToString();
        }

        // Ce qu'un atelier ferait à cette place, et ce qui l'y retarde.
        public static string DireLAtelier(AtelierPrevu a)
        {
            var s = new StringBuilder("Atelier : ").Append(TexteDuMonde.Nombre(a.Bras)).Append(" bras, ").Append(TexteDuMonde.Masse(a.KgParJour)).Append(" par jour (").Append(a.ProduitDit.ToLowerInvariant()).Append(")");
            s.Append("\nLeur journée : ").Append(EnParts(("à l'établi", a.ALEtabli), ("à chercher la matière", a.ALaMatiere), ("à porter l'eau", a.ALEau), ("en chemin", a.EnChemin)));
            return s.Append("\nHalle à ").Append(TexteDuMonde.Nombre((long)Math.Round(a.HalleM))).Append(" m, rivière à ").Append(TexteDuMonde.Nombre((long)Math.Round(a.RiviereM))).Append(" m").Append(a.DansLesMurs ? "" : ", hors les murs").ToString();
        }
        // Des parts d'un tout, de la plus grande à la plus petite ; celles qui n'atteignent pas un centième se taisent.
        static string EnParts(params (string dite, double part)[] parts) => string.Join(", ", parts.Where(p => p.part >= 0.01).OrderByDescending(p => p.part).Select(p => Math.Round(p.part * 100).ToString("0") + "\u00A0% " + p.dite));

        // Un chantier ouvert : ses étapes, ce qui lui reste, ce qui l'arrête.
        public static string DireLeChantier(ChantierLu c)
        {
            var s = new StringBuilder(); foreach (var e in c.Etapes) s.Append(s.Length > 0 ? "\n" : "").Append(e.Dite).Append(" : ").Append(e.Part <= 0 ? "à venir" : Mathf.FloorToInt((float)e.Part * 100) + " %");
            s.Append("\n\nReste : ").Append(TexteDuMonde.Jours(c.JoursRestants)).Append(", ").Append(TexteDuMonde.Masse(c.GrainRestantKg)).Append(" de grain");
            if (c.BoisKg > 0) s.Append("\nBois livré : ").Append(TexteDuMonde.Masse(c.BoisLivreKg)).Append(" sur ").Append(TexteDuMonde.Masse(c.BoisKg));
            if (c.PlanchesKg > 0) s.Append("\nPlanches livrées : ").Append(TexteDuMonde.Masse(c.PlanchesLivreesKg)).Append(" sur ").Append(TexteDuMonde.Masse(c.PlanchesKg));
            if (c.PierreKg > 0) s.Append("\nPierre livrée : ").Append(TexteDuMonde.Masse(c.PierreLivreeKg)).Append(" sur ").Append(TexteDuMonde.Masse(c.PierreKg));
            return s.Append("\n").Append(c.Arret != null ? Arret(c.Arret) : c.Bras > 0 ? "Au travail hier : " + TexteDuMonde.Nombre(c.Bras) + " bras" : "Les premiers bras arrivent au jour suivant.").ToString();
        }

        // Pourquoi personne n'a travaillé : les mots du monde, dits au joueur.
        public static string Arret(string motif)
        {
            switch (motif)
            {
                case "sans_grain": return "À l'arrêt : le grenier n'a plus de quoi payer les journées.";
                case "sans_bras": return "À l'arrêt : tous les bras sont pris.";
                case "place_assiegee": return "À l'arrêt : la place est assiégée.";
                case "payeur_absent": return "À l'arrêt : personne ne paie.";
                default: return "À l'arrêt : le monde ne sait pas qui pourrait y travailler.";
            }
        }

        static string Refus(string raison) { string dit = TexteDuMonde.Interdit(raison) == null && TexteDuMonde.SansUnite(raison) == null ? raison : null; return dit == null ? "Le monde refuse ce chantier." : "Impossible : " + dit + "."; }

        // Combien de chantiers sont ouverts, quand rien n'est choisi.
        public static string DireLesChantiers(IReadOnlyList<ChantierLu> tous)
        {
            if (tous.Count == 0) return ""; int maisons = tous.Count(c => c.Ouvrage == ClientCite.MAISON); var dits = new List<string>(); if (maisons > 0) dits.Add(TexteDuMonde.Nombre(maisons) + (maisons > 1 ? " maisons" : " maison"));
            if (tous.Any(c => c.Ouvrage == ClientCite.FORTERESSE)) dits.Add("le château"); if (tous.Any(c => c.Ouvrage == ClientCite.ENCEINTE)) dits.Add("les murs"); return "\n\nEn chantier : " + string.Join(", ", dits) + ".";
        }

        // Le feuillet du bourg : la ville que le monde sert, ses réserves, et ce que ses travaux lui ont déjà valu.
        public static string DireLeBourg(CiteLue c, SiteLu s)
        {
            var t = new StringBuilder(c.Nom).Append(" · ").Append(TexteDuMonde.Date(c.Date)); t.Append("\n").Append(TexteDuMonde.Nombre(c.Habitants)).Append(" habitants, ").Append(TexteDuMonde.Nombre(c.Foyers)).Append(" foyers");
            if (c.Forteresse > 0) t.Append("\nChâteau : ").Append(s.EtapesDeLaForteresse[c.Forteresse - 1]); if (c.Enceinte > 0) t.Append("\nMurs : ").Append(s.Enceintes[c.Enceinte - 1].Nom);
            t.Append("\n\nGrain au grenier : ").Append(TexteDuMonde.Masse(c.GrenierKg)); if (c.PromisKg > 0) t.Append(", dont ").Append(TexteDuMonde.Masse(c.PromisKg)).Append(" promis aux chantiers");
            t.Append("\nBois sur pied : ").Append(TexteDuMonde.Masse(c.BoisSurPiedKg)).Append("\nPierre à tirer : ").Append(TexteDuMonde.Masse(c.PierreEnPlaceKg));
            if (c.Effets.Count > 0) { t.Append("\n\nCe que les travaux ont changé :"); foreach (var e in c.Effets) t.Append("\n").Append(e.Nom).Append(", ").Append(e.GrandeurDite.ToLowerInvariant()).Append(" : ").Append(TexteDuMonde.Pourcentage(e.Valeur)); }
            return t.ToString();
        }
    }
}
