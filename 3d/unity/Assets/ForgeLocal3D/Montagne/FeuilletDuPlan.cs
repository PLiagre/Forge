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
    // Les vues du plan : la ville pâlit comme une maquette, et chaque maison y prend la teinte du mot que le monde dit de sa place — l'eau
    // qu'elle boit, sa foule, sa fièvre, son feu, ses chemins. Le feuillet dit ce que la vue regarde, ses quatre mots et combien de maisons
    // les portent, celui de la maison choisie, et ce que ce plan promet. Sur l'eau, une étiquette tient à chaque puits. Tout est servi.
    public sealed class FeuilletDuPlan : MonoBehaviour
    {
        public const string TITRE = "Le plan de la ville", INVITE = "Cliquez une maison : son mot, et ce qu'il mesure.";
        public const float LARGEUR = 560; const float MARGE = 24, HAUT = 88, ECART = 10, PLACE = LARGEUR - 2 * MARGE;
        const float PALIT = 3.5f, AU_DESSUS = 5, FIL = 14; // par seconde ; de combien de mètres le pied d'une étiquette passe le sol, et ce que son fil prend au moins d'écran
        static readonly TimeSpan DELAI = TimeSpan.FromSeconds(10);

        public bool Ouvert => feuillet != null && feuillet.gameObject.activeSelf;
        public string Vue { get; private set; } = ClientQuartiers.EAU;
        public int? Maison { get; private set; }       // le lot dont on dit le mot
        public QuartiersLus Lus { get; private set; }  // nul avant la première lecture
        public string Absence { get; private set; }
        public bool AJour => Lus != null && lecture == null && Lus.Tick >= cite.Etat.Tick;
        public string Texte => string.Join("\n", feuillet.GetComponentsInChildren<Text>().Select(t => t.text));
        public IEnumerable<string> Etiquettes => etiquettes.Where(e => racine.gameObject.activeSelf && e.papier.Visible).Select(e => e.papier.Mots);

        CiteDeMontagne cite; PosteDeLaCite poste; Camera oeil; RectTransform feuillet, bourg, toile, racine, filet; Text dit, choisie, promesse; readonly Dictionary<string, Button> onglets = new Dictionary<string, Button>(); readonly List<LigneDeLegende> legende = new List<LigneDeLegende>();
        readonly List<(EtiquetteDeLieu papier, Vector3 ou)> etiquettes = new List<(EtiquetteDeLieu, Vector3)>(); string etiquete; Task<Lecture<QuartiersLus>> lecture; float prochaine, pale;

        // `bourg` : le feuillet dont il prend la place.
        public void Preparer(CiteDeMontagne cite, PosteDeLaCite poste, Camera oeil, RectTransform bourg)
        {
            this.cite = cite; this.poste = poste; this.oeil = oeil; this.bourg = bourg; toile = (RectTransform)poste.Toile.transform; feuillet = SocleInterface.Panneau(toile, TITRE, MARGE, MARGE, LARGEUR, 200);
            Text Ecrit(string nom, int taille, string jeton) { var t = SocleInterface.Texte(feuillet, "", MARGE, HAUT, PLACE, taille); t.name = nom; t.color = SocleInterface.Couleur(jeton); t.supportRichText = false; return t; }
            dit = Ecrit("Ce que regarde la vue", SocleInterface.Corps, "encre"); choisie = Ecrit("Le mot de la maison", SocleInterface.Corps, "encre"); promesse = Ecrit("Ce que ce plan promet", SocleInterface.Corps, "encre"); SocleInterface.Croix(feuillet, Fermer, "Ferme le plan.");
            racine = new GameObject("Étiquettes du plan", typeof(RectTransform)).GetComponent<RectTransform>(); racine.SetParent(toile, false); racine.anchorMin = Vector2.zero; racine.anchorMax = Vector2.one; racine.offsetMin = racine.offsetMax = Vector2.zero; racine.SetAsFirstSibling(); // sous les feuillets
            feuillet.gameObject.SetActive(false); cite.Change += Peindre;
        }

        // ---------- Ouvrir, choisir, fermer ----------

        public void Basculer() { if (Ouvert) Fermer(); else Ouvrir(); }
        public void Ouvrir(string vue = null) { if (feuillet == null) return; poste.Livre.Fermer(); feuillet.gameObject.SetActive(true); bourg.gameObject.SetActive(false); poste.Habitants.Dessus = feuillet; prochaine = 0; Montrer(vue ?? Vue); }
        public void Fermer() { if (!Ouvert) return; feuillet.gameObject.SetActive(false); bourg.gameObject.SetActive(true); poste.Habitants.Dessus = bourg; Maison = null; Peindre(); }
        public void Montrer(string vue) { Vue = vue; Ecrire(); Peindre(); }
        // Dit le mot de cette maison ; nul : plus aucune.
        public void Juger(int? lot) { if (Maison == lot) return; Maison = lot; Ecrire(); }

        int Rang => Lus.Vues.FindIndex(v => v.Vue == Vue);
        void Peindre()
        {
            if (cite == null) return; int k = Lus == null || !Ouvert ? -1 : Rang; if (k < 0) cite.Peindre(null); else cite.Peindre(lot => Lus.Maisons.TryGetValue(lot, out var m) ? m.Classes[k] : -1);
        }

        void Update()
        {
            float voulu = Ouvert ? 1 : 0; if (pale != voulu) { pale = Mathf.MoveTowards(pale, voulu, Time.unscaledDeltaTime * PALIT); VilleDeMontagne.Maquette = Mathf.SmoothStep(0, 1, pale); }
            if (Ouvert && cite != null && cite.Etat != null) Lire();
        }
        void OnDestroy() { VilleDeMontagne.Maquette = 0; if (cite != null) cite.Change -= Peindre; }

        // Le plan se relit chaque jour du monde, deux fois par seconde au plus.
        void Lire()
        {
            if (lecture != null)
            {
                if (!lecture.IsCompleted) return; var fini = lecture; lecture = null; var l = fini.IsFaulted ? Lecture<QuartiersLus>.Absent("plan : " + fini.Exception.GetBaseException().Message) : fini.Result;
                Absence = l.Absence; if (l.Presente) { Lus = l.Donnees; if (legende.Count == 0) Monter(); Etiqueter(); Peindre(); } else { prochaine = Time.realtimeSinceStartup + 2; Debug.LogWarning("PLAN : " + Absence, this); } Ecrire(); return;
            }
            if (Time.realtimeSinceStartup < prochaine || Lus != null && Absence == null && Lus.Tick >= cite.Etat.Tick) return;
            prochaine = Time.realtimeSinceStartup + 0.5f; int port = cite.port; long cellule = cite.cellule; lecture = Task.Run(() => { using (var client = new ClientQuartiers(port, DELAI)) return client.Lire(cellule); });
        }

        // ---------- Le feuillet ----------

        // Un onglet par vue que le monde sert, large comme son nom le demande ; et quatre rangs de légende.
        void Monter()
        {
            var noms = Lus.Vues.ConvertAll(v => { dit.text = v.Nom; return dit.preferredWidth; }); float blanc = (PLACE - (noms.Count - 1) * ECART - noms.Sum()) / noms.Count, x = MARGE;
            for (int k = 0; k < noms.Count; k++) { string vue = Lus.Vues[k].Vue; float large = Mathf.Floor(noms[k] + blanc); onglets[vue] = SocleInterface.Commande(feuillet, Lus.Vues[k].Nom, x, HAUT, large, () => Montrer(vue), MotsDuLivre.Phrase(Lus.Vues[k].Dit)); x += large + ECART; }
            foreach (var teinte in SocleInterface.TeintesDuPlan) legende.Add(new LigneDeLegende(feuillet, MARGE, PLACE, teinte)); filet = SocleInterface.Separateur(feuillet, MARGE, 0, PLACE);
        }

        void Ecrire()
        {
            float y = HAUT; void Placer(Text t, string ecrit) { bool la = !string.IsNullOrEmpty(ecrit); if (t.gameObject.activeSelf != la) t.gameObject.SetActive(la); if (!la) return; t.text = ecrit; float haut = Mathf.Ceil(t.preferredHeight * 1.05f) + 2; t.rectTransform.anchoredPosition = new Vector2(MARGE, -y); t.rectTransform.SetSizeWithCurrentAnchors(RectTransform.Axis.Vertical, haut); y += haut + ECART; }
            int k = Lus == null ? -1 : Rang;
            if (k < 0) { Placer(dit, Absence == null ? "Le plan attend le monde." : TexteDuMonde.Absence(Absence)); Placer(choisie, null); Placer(promesse, null); }
            else
            {
                var v = Lus.Vues[k]; y += SocleInterface.HauteurCommande + ECART + 2; Placer(dit, MotsDuLivre.Phrase(v.Dit) + (Absence == null ? "" : " Ce plan ne suit plus le monde."));
                for (int mot = 0; mot < legende.Count; mot++) { legende[mot].Ecrire(y, v.Mots[mot], MotsDuLivre.Compter(Lus.Maisons.Values.Count(m => m.Classes[k] == mot), "maison", "maisons")); y += LigneDeLegende.HAUTEUR; }
                y += ECART; MaisonJugee ici = null; if (Maison != null) Lus.Maisons.TryGetValue(Maison.Value, out ici); string mesure = ici == null ? null : MotsDuPlan.Mesurer(v.Vue, ici.Mesures[k], Lus.Ans);
                choisie.color = SocleInterface.Couleur(ici == null ? "secondaire" : "encre"); Placer(choisie, ici == null ? INVITE : v.Nom + ", pour cette maison : " + v.Mots[ici.Classes[k]].ToLowerInvariant() + (mesure == null ? "." : ", " + mesure + ".")); filet.anchoredPosition = new Vector2(MARGE, -y); y += ECART + 4; Placer(promesse, MotsDuPlan.Promettre(Lus.Attendu, Lus.Ans));
            }
            foreach (var o in onglets) SocleInterface.Enfoncer(o.Value, o.Key == Vue); feuillet.SetSizeWithCurrentAnchors(RectTransform.Axis.Vertical, y + MARGE - ECART);
        }

        // ---------- Les puits sur la carte ----------

        // Une étiquette par point d'eau : son nom, le mot de son eau, ceux qui y boivent. Elles ne se refont que si l'une change.
        void Etiqueter()
        {
            string Mots(PointDEau p) => p.Nom + "\n" + p.Mot + ", " + MotsDuLivre.Compter(p.Habitants, "habitant", "habitants"); string voulu = string.Join("\n", Lus.Points.Select(Mots)); if (voulu == etiquete) return;
            etiquete = voulu; foreach (var e in etiquettes) e.papier.Oter(); etiquettes.Clear();
            foreach (var p in Lus.Points) { var ou = OuEst(p); etiquettes.Add((new EtiquetteDeLieu(racine, Mots(p), SocleInterface.TeintesDuPlan[p.Classe]), new Vector3(ou.x, cite.Sol(ou.x, ou.y) + AU_DESSUS, ou.y))); }
        }

        // Un puits qu'on a creusé est sur son lot, un commun à sa place ; la rivière se dit là où elle passe au plus près du bourg.
        Vector2 OuEst(PointDEau p)
        {
            var s = cite.Site; if (p.Lot >= 0) return CiteDeMontagne.PuitsDuLot(s.Lots[p.Lot]).Milieu; var commun = s.Communs.Find(c => c.Nom == p.Nom); return commun != null ? commun.Milieu : s.Eau.Select(e => new Vector2(e.x, e.y)).OrderBy(e => e.sqrMagnitude).First();
        }

        // Chacune se tient au-dessus de son puits ; deux qui se couvriraient s'étagent.
        void LateUpdate()
        {
            bool la = Ouvert && Vue == ClientQuartiers.EAU && Lus != null; if (racine != null && racine.gameObject.activeSelf != la) racine.gameObject.SetActive(la); if (!la) return; var poses = new List<Rect>();
            foreach (var (papier, q) in etiquettes.Select(e => (e.papier, q: oeil.WorldToViewportPoint(e.ou))).OrderBy(x => x.q.y))
            {
                papier.Visible = q.z > 0 && q.x > -0.1f && q.x < 1.1f && q.y > -0.1f && q.y < 1.1f; if (!papier.Visible) continue;
                var pied = new Vector2((q.x - 0.5f) * toile.rect.width, (q.y - 0.5f) * toile.rect.height); var r = new Rect(pied.x - papier.Taille.x / 2, pied.y + FIL, papier.Taille.x, papier.Taille.y);
                for (int essai = 0; essai < poses.Count; essai++) foreach (var autre in poses) if (r.Overlaps(autre)) r.y = autre.yMax + FIL / 2; poses.Add(r); papier.Placer(pied, r.y);
            }
        }
    }
}
