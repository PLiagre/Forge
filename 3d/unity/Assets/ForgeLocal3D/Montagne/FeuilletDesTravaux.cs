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
    // dit, et le geste qui l'ordonne. Une maison se bâtit, s'améliore, ou change de métier en restant debout. Le coût, la durée, l'effet,
    // ce qu'un atelier ferait à cette place et le refus viennent du devis que rend le service ; l'ordre part au monde, et le décor attend
    // qu'il l'ait accepté.
    public sealed class FeuilletDesTravaux : MonoBehaviour
    {
        public const string TITRE = "Les travaux", CHATEAU = "Le château", MURS = "Les murs", BATIR = "Bâtir", AMELIORER = "Améliorer", AMENAGER = "Aménager", AGRANDIR = "Agrandir", RELEVER = "Relever", CREUSER = "Creuser";
        public const string INVITE = "Cliquez une parcelle libre pour y bâtir, une maison pour l'améliorer ou en changer le métier, le château ou les murs pour les agrandir.";
        public const float LARGEUR = 560; const float MARGE = 24, HAUT = 88, ECART = 10;
        const float SITUATION = 58, DETAIL = 330, ATELIER = 200; // la place gardée à ce qu'est la cible, à son devis, et à ce qu'un atelier y ferait : l'ordre ne bouge pas quand ils arrivent
        const int PAR_RANGEE = 5; // les usages d'une maison, côte à côte
        static readonly string[] D_ABORD = { "logis", "echoppe", "etable", ClientCite.PUITS }; // ce qui sert à tous d'abord, puis les ateliers, dans l'ordre du monde
        static readonly TimeSpan DELAI = TimeSpan.FromSeconds(10);

        public (string ouvrage, int lot)? Cible { get; private set; }
        public string Usage { get; private set; }         // ce qu'on ferait de cette maison ; le sien, on l'améliore telle qu'elle est
        public bool Montre => Cible != null || poste.Construit;
        public DevisDeChantier Devis { get; private set; } // nul tant que le monde n'a pas répondu pour cette cible
        public RectTransform Feuillet => feuillet;
        public FeuilletDeLaPlace Place { get; private set; } // à côté du devis : ce que l'endroit vaudrait
        public string Texte => tete.text + "\n" + texte.text + (Place.Montre ? "\n" + Place.Texte : "");
        public Button Ordonner { get; private set; }
        public bool Pret => Ordonner.gameObject.activeSelf && Ordonner.interactable;

        CiteDeMontagne cite; PosteDeLaCite poste; RectTransform feuillet; Text tete, texte, mot; Button chateau, murs; readonly Dictionary<string, Button> usages = new Dictionary<string, Button>();
        Task<Lecture<DevisDeChantier>> lecture; Task<RecuIntention> depot; string demandee, lue, absence, reponse; float prochaine; bool mis;

        public void Preparer(CiteDeMontagne cite, PosteDeLaCite poste)
        {
            this.cite = cite; this.poste = poste; Place = new FeuilletDeLaPlace(poste.Toile.transform, LARGEUR + 2 * MARGE - ECART); feuillet = SocleInterface.Panneau(poste.Toile.transform, TITRE, 0, 0, LARGEUR, 200); feuillet.anchorMin = feuillet.anchorMax = feuillet.pivot = new Vector2(1, 1); feuillet.anchoredPosition = new Vector2(-MARGE, -MARGE);
            tete = SocleInterface.Texte(feuillet, "", MARGE, HAUT, LARGEUR - 2 * MARGE); tete.name = "Ce qu'on a choisi"; texte = SocleInterface.Texte(feuillet, "", MARGE, HAUT, LARGEUR - 2 * MARGE); texte.name = "Texte des travaux";
            Button Commande(string nom, float largeur, Action action, string phrase) => SocleInterface.Commande(feuillet, nom, 0, 0, largeur, action, phrase);
            float part = (LARGEUR - 2 * MARGE - (PAR_RANGEE - 1) * ECART) / PAR_RANGEE;
            foreach (var u in cite.Etat.Usages.OrderBy(u => (uint)Array.IndexOf(D_ABORD, u.Key))) { string usage = u.Key; usages[usage] = Commande(u.Value, part, () => { Usage = usage; }, usage == ClientCite.PUITS ? "Creuse un puits au bord de la rue, à la place d'une maison." : "Choisit ce qu'on fera de cette maison."); }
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
            if (cible is (ClientCite.MAISON, int lot)) Usage = (cite.MaisonSur(lot) ?? cite.Site.Lots[lot]).Usage;
            poste.Plan.Choisir(cible == null ? null : cite.Contours(cible.Value.ouvrage, cible.Value.lot));
        }

        // Choisit un ouvrage par son nom : il peut être hors de vue, la caméra va le chercher.
        void Montrer((string ouvrage, int lot) cible) { Viser(cible); poste.Cadrer(cite.Contours(cible.ouvrage, cible.lot)); }

        ChantierLu Chantier => Cible == null ? null : cite.Chantiers.FirstOrDefault(c => (c.Ouvrage, c.Lot) == Cible.Value);
        bool Promis => Cible != null && cite.Promis(Cible.Value.ouvrage, Cible.Value.lot);
        bool Maison => Cible != null && Cible.Value.ouvrage == ClientCite.MAISON;
        // Ce que l'ordre ferait de la cible : l'agrandir, y bâtir, l'améliorer telle qu'elle est, ou en changer le métier.
        string Ordre { get { if (!Maison) return AGRANDIR; var l = cite.MaisonSur(Cible.Value.lot); return l == null ? BATIR : l.Usage == Usage ? AMELIORER : AMENAGER; } }

        void Update()
        {
            if (cite == null || cite.Etat == null) return;
            bool montre = Montre; if (feuillet.gameObject.activeSelf != montre) feuillet.gameObject.SetActive(montre); if (!montre) { Place.Montrer(null); return; }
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
            var (ouvrage, lot) = Cible.Value; string usage = Ordre == BATIR || Ordre == AMENAGER ? Usage : null, maison = cite.Etat.Joueur; int port = cite.port; long cellule = cite.cellule; demandee = voulue; prochaine = Time.realtimeSinceStartup + 0.5f;
            lecture = Task.Run(() => { using (var client = new ClientCite(port, DELAI)) return client.Deviser(cellule, maison, ouvrage, lot, usage); });
        }
        // Ce qu'il faut demander au monde ; nul s'il n'y a rien à chiffrer.
        string Demande() => Cible == null || cite.Etat.Joueur == null || cite.Etat.Joueur != cite.Etat.Maitre || Chantier != null || Promis ? null : cite.Etat.Tick + " " + Cible.Value.ouvrage + " " + Cible.Value.lot + " " + (Maison ? Ordre + " " + Usage : "");

        void Deposer()
        {
            if (!Pret || depot != null) return; var (ouvrage, lot) = Cible.Value; string maison = cite.Etat.Joueur; long cellule = cite.cellule; int port = cite.port;
            string geste = Ordre == AGRANDIR ? ClientCite.Agrandir(maison, cellule, ouvrage) : Ordre == BATIR ? ClientCite.Batir(maison, cellule, lot, Usage) : Ordre == AMELIORER ? ClientCite.Ameliorer(maison, cellule, lot) : ClientCite.Amenager(maison, cellule, lot, Usage);
            reponse = null; depot = Task.Run(() => { using (var client = new ClientIntention(port, DELAI)) return client.Deposer(geste); });
        }
        void Repondre()
        {
            if (depot == null || !depot.IsCompleted) return; var fini = depot; depot = null;
            if (fini.IsFaulted) reponse = "Le monde ne répond pas."; else if (!fini.Result.Presente) reponse = "Le monde ne répond pas."; else if (!fini.Result.Acceptee) reponse = Refus(fini.Result.Erreur); else { lue = null; cite.Relire(); }
        }

        void Ecrire()
        {
            var c = Chantier; string ici = Cible == null ? "" : c != null ? Nommer(c) + (c.Amenagement ? "\nOn en refait le dedans" : "\nEn chantier") : Situer(), dit;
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
            bool maison = Maison && c == null && !Promis, choix = Cible == null, ordre = Cible != null && c == null && !Promis && Devis != null; if (Devis != null && Maison && Devis.Usage != null && Devis.Usage != Usage) ordre = false; // le devis d'un autre usage : le bon arrive
            string nom = Ordre != BATIR ? Ordre : Usage == ClientCite.PUITS ? CREUSER : cite.RuineSur(Cible.Value.lot) != null ? RELEVER : BATIR;
            if (ordre) Place.Montrer(Devis.Endroit); else if (maison && Demande() != null && absence == null) Place.Attendre(); else Place.Montrer(null);
            if (tete.text != ici || texte.text != dit || !mis || Ordonner.gameObject.activeSelf != ordre || chateau.gameObject.activeSelf != choix) { tete.text = ici; texte.text = dit; Disposer(maison, choix, ordre); mis = true; }
            if (mot.text != nom) mot.text = nom; bool prete = ordre && Devis.Refus == null && depot == null; if (Ordonner.interactable != prete) Ordonner.interactable = prete;
            foreach (var u in usages) SocleInterface.Enfoncer(u.Value, u.Key == Usage);
        }

        // De haut en bas : ce qu'on a choisi, ce qu'on en ferait, ce que le monde en dit, l'ordre.
        void Disposer(bool maison, bool choix, bool ordre)
        {
            float y = HAUT, x = MARGE; void Poser(Button b, bool la, float ou) { b.gameObject.SetActive(la); ((RectTransform)b.transform).anchoredPosition = new Vector2(ou, -y); }
            if (!choix) y += SITUATION; int k = 0;
            foreach (var u in usages) // un puits se creuse, il ne remplace pas une maison debout
            {
                bool offert = maison && (u.Key != ClientCite.PUITS || cite.MaisonSur(Cible.Value.lot) == null); var b = u.Value; Poser(b, offert, x); if (!offert) continue;
                x += ((RectTransform)b.transform).sizeDelta.x + ECART; if (++k % PAR_RANGEE == 0) { x = MARGE; y += SocleInterface.HauteurCommande + ECART; }
            }
            if (k % PAR_RANGEE > 0) y += SocleInterface.HauteurCommande + ECART;
            float haut = Mathf.Ceil(texte.preferredHeight * 1.1f) + 2; texte.rectTransform.anchoredPosition = new Vector2(MARGE, -y); texte.rectTransform.SetSizeWithCurrentAnchors(RectTransform.Axis.Vertical, haut); y += Mathf.Max(haut, choix ? 0 : DETAIL + (maison && Array.IndexOf(D_ABORD, Usage) < 0 ? ATELIER : 0)) + ECART;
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
            var l = cite.MaisonSur(lot); string ici = Quartier(s.Lots[lot].Quartier), foyers = MotsDuLivre.Compter(s.Lots[lot].Foyers, "foyer", "foyers"); var ruine = cite.RuineSur(lot);
            if (ruine != null) return "Maison brûlée " + IlYA(ruine.IlYAJours) + ", " + ici + "\nPlace pour " + foyers + ". Ses pierres resservent.";
            return l == null ? "Parcelle libre, " + ici + "\nPlace pour " + foyers : Nommer(l.Niveau, l.Usage) + ", " + ici + "\nLogement de " + foyers;
        }
        public static string IlYA(long jours) => jours <= 0 ? "aujourd'hui" : jours == 1 ? "hier" : "il y a " + TexteDuMonde.Jours(jours);
        public static string Quartier(string q) => q == "terrasse" ? "sous le château" : q == "faubourg" ? "au faubourg" : q == "village" ? "au village" : "dans le bourg";
        public static string Nommer(CiteLue c, int niveau, string usage) => usage == ClientCite.PUITS ? c.Usages[usage] : c.Niveaux[niveau - 1] + ", " + c.Usages[usage].ToLowerInvariant();
        string Nommer(int niveau, string usage) => Nommer(cite.Etat, niveau, usage);
        string Nommer(ChantierLu c) => c.Ouvrage == ClientCite.FORTERESSE ? cite.Site.EtapesDeLaForteresse[c.Vers - 1] : c.Ouvrage == ClientCite.ENCEINTE ? cite.Site.Enceintes[c.Vers - 1].Nom : Nommer(c.Vers, c.Usage);

        // Un devis pour le joueur : ce qu'on bâtirait, ce que ça change, ce que ça coûte, et le refus s'il y en a un.
        public static string DireLeDevis(DevisDeChantier d)
        {
            if (!d.Chiffre) return Refus(d.Refus);
            var s = new StringBuilder(d.Nom).Append(d.Geste == ClientCite.AMENAGER ? " : elle reste debout, on n'en refait que le dedans.\n" : ".\n").Append(MotsDuLivre.Phrase(d.Dit)).Append("\n");
            foreach (var e in d.Effets) s.Append("\n").Append(e.GrandeurDite).Append(" : ").Append(TexteDuMonde.Pourcentage(e.Valeur));
            s.Append("\nDurée : ").Append(TexteDuMonde.Jours(d.Jours)).Append(", ").Append(TexteDuMonde.Nombre(d.BrasParJour)).Append(" bras par jour");
            s.Append("\nGrain des journées : ").Append(TexteDuMonde.Masse(d.GrainKg)); if (d.AvanceKg < d.GrainKg) s.Append(", dont ").Append(TexteDuMonde.Masse(d.AvanceKg)).Append(" au grenier pour commencer");
            s.Append("\nBois à abattre : ").Append(TexteDuMonde.Masse(d.BoisKg)); if (d.PlanchesKg > 0) s.Append("\nPlanches de la halle : ").Append(TexteDuMonde.Masse(d.PlanchesKg)); s.Append("\nPierre à tirer : ").Append(TexteDuMonde.Masse(d.PierreKg));
            if (d.Atelier != null) s.Append("\n\n").Append(DireLAtelier(d.Atelier));
            return d.Refus == null ? s.ToString() : s.Append("\n\n").Append(Refus(d.Refus)).ToString();
        }

        // Ce qu'un atelier ferait à cette place, ce que la ville en tirerait, ce qu'il lui faudrait, et où passerait la journée de ses gens.
        public static string DireLAtelier(AtelierPrevu a)
        {
            var s = new StringBuilder("Atelier : ").Append(TexteDuMonde.Nombre(a.Bras)).Append(" bras, ").Append(MotsDuLivre.Peser(a.KgParJour)).Append(" ").Append(MotsDuLivre.De(a.ProduitDit.ToLowerInvariant())).Append(" par jour.\n").Append(Servir(a));
            if (a.Matieres.Count > 0) s.Append("\nIl lui faut chaque jour ").Append(string.Join(" et ", a.Matieres.Select(m => MotsDuLivre.Peser(m.KgParJour) + " " + MotsDuLivre.De(m.Nom.ToLowerInvariant())))).Append(".");
            s.Append("\nLeur journée : ").Append(EnParts(("à l'établi", a.ALEtabli), ("à chercher la matière", a.ALaMatiere), ("à porter leur ouvrage à la halle", a.ALaHalle), ("à porter l'eau", a.ALEau), ("en chemin", a.EnChemin)));
            return s.Append("\nHalle à ").Append(TexteDuMonde.Nombre((long)Math.Round(a.HalleM))).Append(" m, rivière à ").Append(TexteDuMonde.Nombre((long)Math.Round(a.RiviereM))).Append(" m").Append(a.DansLesMurs ? "" : ", hors les murs").ToString();
        }
        // À quoi servirait son ouvrage, les autres ateliers de la ville travaillant : tout, une part, ou rien, et ce qui l'en empêche.
        static string Servir(AtelierPrevu a)
        {
            string manque = "La ville en manque de " + MotsDuLivre.Peser(a.ManqueKgParJour) + " par jour"; bool rien = a.UtileKgParJour < a.KgParJour / 100;
            if (a.Frein == null) return manque + " : tout servira."; if (a.Frein == AtelierPrevu.HALLE_PLEINE) return rien ? "La ville n'en manque pas : son ouvrage resterait à la halle." : manque + " : le reste attendrait à la halle.";
            string faute = "faute " + MotsDuLivre.De(a.Matieres.First(m => m.Matiere == a.Frein).Nom.ToLowerInvariant()); return manque + ", mais " + faute + (rien ? ", il n'y changerait rien." : ", il n'en ferait que " + MotsDuLivre.Peser(a.UtileKgParJour) + ".");
        }
        // Des parts d'un tout, de la plus grande à la plus petite ; celles qui n'atteignent pas un centième se taisent.
        static string EnParts(params (string dite, double part)[] parts) => string.Join(", ", parts.Where(p => p.part >= 0.01).OrderByDescending(p => p.part).Select(p => Math.Round(p.part * 100).ToString("0") + "\u00A0% " + p.dite));

        // Un chantier ouvert : les étapes qu'il passe, ce qui lui reste, ce qui l'arrête.
        public static string DireLeChantier(ChantierLu c)
        {
            var s = new StringBuilder(); foreach (var e in c.Etapes.Where(e => e.Prevue)) s.Append(s.Length > 0 ? "\n" : "").Append(e.Dite).Append(" : ").Append(e.Part <= 0 ? "à venir" : Mathf.FloorToInt((float)e.Part * 100) + " %");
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
                case "reserve": return "À l'arrêt : il ne reste au grenier que la réserve que vous gardez.";
                case "place_assiegee": return "À l'arrêt : la place est assiégée.";
                case "payeur_absent": return "À l'arrêt : personne ne paie.";
                default: return "À l'arrêt : le monde ne sait pas qui pourrait y travailler.";
            }
        }

        static string Refus(string raison) { string dit = TexteDuMonde.Interdit(raison) == null && TexteDuMonde.SansUnite(raison) == null ? raison : null; return dit == null ? "Le monde refuse ce chantier." : "Impossible : " + dit + "."; }

        // Combien de chantiers sont ouverts, quand rien n'est choisi.
        public static string DireLesChantiers(IReadOnlyList<ChantierLu> tous)
        {
            if (tous.Count == 0) return ""; int puits = tous.Count(c => c.Usage == ClientCite.PUITS), maisons = tous.Count(c => c.Ouvrage == ClientCite.MAISON) - puits; var dits = new List<string>(); if (maisons > 0) dits.Add(MotsDuLivre.Compter(maisons, "maison", "maisons")); if (puits > 0) dits.Add(MotsDuLivre.Compter(puits, "puits", "puits"));
            if (tous.Any(c => c.Ouvrage == ClientCite.FORTERESSE)) dits.Add("le château"); if (tous.Any(c => c.Ouvrage == ClientCite.ENCEINTE)) dits.Add("les murs"); return "\n\nEn chantier : " + string.Join(", ", dits) + ".";
        }

        // Le feuillet du bourg : la ville que le monde sert, ses malheurs, ses réserves, et ce que ses travaux lui ont déjà valu. `malades` :
        // ceux que la fièvre tient au lit.
        public static string DireLeBourg(CiteLue c, SiteLu s, long malades = 0)
        {
            var t = new StringBuilder(c.Nom).Append(" · ").Append(TexteDuMonde.Date(c.Date)); t.Append("\n").Append(TexteDuMonde.Nombre(c.Habitants)).Append(" habitants, ").Append(TexteDuMonde.Nombre(c.Foyers)).Append(" foyers");
            if (c.Forteresse > 0) t.Append("\nChâteau : ").Append(s.EtapesDeLaForteresse[c.Forteresse - 1]); if (c.Enceinte > 0) t.Append("\nMurs : ").Append(s.Enceintes[c.Enceinte - 1].Nom);
            if (malades > 0) t.Append("\nFièvre : ").Append(MotsDuLivre.Compter(malades, "malade", "malades")).Append(" au lit"); if (c.Ruines.Count > 0) t.Append("\nBrûlées : ").Append(MotsDuLivre.Compter(c.Ruines.Count, "maison", "maisons")).Append(" en ruine, la dernière ").Append(IlYA(c.Ruines.Min(r => r.IlYAJours)));
            t.Append("\n\nGrain au grenier : ").Append(TexteDuMonde.Masse(c.GrenierKg)); if (c.PromisKg > 0) t.Append(", dont ").Append(TexteDuMonde.Masse(c.PromisKg)).Append(" promis aux chantiers");
            t.Append("\nBois sur pied : ").Append(TexteDuMonde.Masse(c.BoisSurPiedKg)).Append("\nPierre à tirer : ").Append(TexteDuMonde.Masse(c.PierreEnPlaceKg));
            if (c.Effets.Count > 0) { t.Append("\n\nCe que les travaux ont changé :"); foreach (var e in c.Effets) t.Append("\n").Append(e.Nom).Append(", ").Append(e.GrandeurDite.ToLowerInvariant()).Append(" : ").Append(TexteDuMonde.Pourcentage(e.Valeur)); }
            return t.ToString();
        }
    }
}
