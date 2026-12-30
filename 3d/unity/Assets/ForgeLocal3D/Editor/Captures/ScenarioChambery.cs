using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using Forge.Interface;
using Forge.Interface.Editor;
using Forge.Montagne;
using Forge.Pont;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.LowLevel;
using UnityEngine.Rendering.Universal;
using UnityEngine.SceneManagement;
using UnityEngine.UI;
using Object = UnityEngine.Object;

namespace ForgeLocal3D.Captures
{
    // Le premier départ conseillé, joué par ses boutons depuis la carte :
    //   1-savoie       la Savoie en tête des départs conseillés, choisie d'avance, puis « Commencer » et le temps lancé ; « Entrer dans la ville » est actif ;
    //   2-entree       le bouton pressé : Chambéry s'ouvre, avec sa forteresse, ses murs, son village, et une maison pour chacune de
    //                  celles que le monde sert ;
    //   3-construire   le mode construction : les parcelles libres, le sol à bâtir, la pente refusée ;
    //   4-printemps, 5-moisson, 6-automne   le monde avance, et la cité prend la saison de la date servie, sans sauter.
    // Chaque scénario vérifie ce qu'il photographie contre une lecture neuve du service, et échoue sinon.
    static class ScenarioChambery
    {
        const string SAVOIE = "grande-12"; const long CHAMBERY = 10433;
        static InvalidOperationException Faux(string raison) => new InvalidOperationException("chambery : " + raison);

        [ScenarioDeCapture("chambery", "1-savoie", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Savoie(Camera camera)
        {
            var e = ScenarioAccueil.OuvrirLaCarte(); while (e.MoveNext()) yield return e.Current;
            var (carte, cabinet, _) = ScenarioAccueil.Lire();
            var conseilles = cabinet.Accueil.Conseilles(); if (conseilles.Count < 2 || conseilles[0].Id != SAVOIE) throw Faux("le premier départ conseillé est « " + (conseilles.Count > 0 ? conseilles[0].Id : "aucun") + " »");
            var panneau = cabinet.Accueil.Panneau; var rangees = panneau.GetComponentsInChildren<Button>().Where(b => conseilles.Any(f => f.Pays.Nom == b.name)).OrderByDescending(b => panneau.InverseTransformPoint(b.transform.position).y).Select(b => b.name).ToList();
            if (rangees.Count != conseilles.Count || rangees[0] != conseilles[0].Pays.Nom) throw Faux("les départs conseillés se lisent « " + string.Join(", ", rangees) + " »");
            // Sa ville est bâtie : l'accueil la montre sans un clic.
            for (var a = AttentesDeCapture.Jusqua(() => cabinet.Accueil.Montree?.Id == SAVOIE && cabinet.Accueil.Commencer.interactable && cabinet.Accueil.TexteDeLaFiche.EndsWith(ScenarioAccueil.VILLE_BATIE, StringComparison.Ordinal), () => "fiche de la Savoie : « " + cabinet.Accueil.TexteDeLaFiche + " »"); a.MoveNext();) yield return null;
            var commencer = ScenarioAccueil.CommencerPuisLancer(cabinet); while (commencer.MoveNext()) yield return commencer.Current;
            for (var a = AttentesDeCapture.Jusqua(() => ScenarioAccueil.Servie(cabinet) == SAVOIE && cabinet.Partie.Jouable != null && cabinet.Partie.Maison?.Presente == true && cabinet.Ville.Actif, () => "après « Commencer » : maison « " + ScenarioAccueil.Servie(cabinet) + " », bouton de la ville " + cabinet.Ville.Actif); a.MoveNext();) yield return null;
            if (cabinet.Partie.Maison.Donnees.Siege.CellId != CHAMBERY) throw Faux("le siège de la Savoie est " + cabinet.Partie.Maison.Donnees.Siege.CellId);
            var s = ScenarioAccueil.Stabiliser(cabinet); while (s.MoveNext()) yield return null;
            yield return carte.camera;
        }

        [ScenarioDeCapture("chambery", "2-entree", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Entree(Camera camera)
        {
            var (_, cabinet, _) = ScenarioAccueil.Lire(); cabinet.Ville.Bouton.onClick.Invoke();
            var e = Dressee(); while (e.MoveNext()) yield return null;
            var cite = Cite(); var plan = GestesDeCapture.Lire(cite.port, CHAMBERY);
            if (cite.cellule != CHAMBERY) throw Faux("la cité ouverte est celle de " + cite.cellule);
            // Chaque maison du dessin est debout, ou en ruine depuis que le feu l'a prise.
            int ruines = plan.Base.Maisons.Count(m => cite.RuineSur((int)m.Lot.Value) != null);
            if (cite.Maisons.Count + ruines != plan.Base.Maisons.Count || plan.Base.Maisons.Any(m => !cite.Maisons.ContainsKey((int)m.Lot.Value) && cite.RuineSur((int)m.Lot.Value) == null)) throw Faux(cite.Maisons.Count + " maisons dressées et " + ruines + " en ruine pour " + plan.Base.Maisons.Count + " servies");
            if (cite.Maisons.Values.Any(b => b.objet == null || !b.objet.activeInHierarchy || b.rendus.Count != KitDeMontagne.NIVEAUX)) throw Faux("une maison comptée ne se voit pas");
            var ville = cite.GetComponent<VilleDeMontagne>(); int Compter(string debut, bool vantaux = false) => ville.Batiments.Count(b => b.objet.name.StartsWith(debut, StringComparison.Ordinal) && b.objet.name.EndsWith(", vantaux", StringComparison.Ordinal) == vantaux);
            if (cite.EtapeDeLaForteresse < 1 || Compter("Château ") < 4 || Compter("Mur ") < 15 || Compter("Porte ") != 3 || Compter("Porte ", vantaux: true) != 3) throw Faux("la forteresse ou les murs manquent : " + Compter("Château ") + " ouvrages, " + Compter("Mur ") + " pans, " + Compter("Porte ") + " portes, " + Compter("Porte ", vantaux: true) + " paires de vantaux");
            int village = cite.Maisons.Keys.Count(r => cite.Site.Lots[r].Quartier == "village"); if (village < 40) throw Faux("le village n'a que " + village + " maisons");
            Debug.Log("CAPTURE chambery : " + cite.Maisons.Count + " maisons servies et dressées, " + ruines + " en ruine, dont " + village + " au village, " + plan.Base.Maisons.Sum(m => m.Foyers) + " foyers, " + ville.Foret.Nombre + " arbres");
            var m = Montrer(ville); while (m.MoveNext()) yield return null;
            yield return ville.vue;
        }

        [ScenarioDeCapture("chambery", "3-construire", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Construire(Camera camera)
        {
            var cite = Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); Bouton(poste, BarreDeLaCite.BATIR).onClick.Invoke();
            for (var a = AttentesDeCapture.Jusqua(() => poste.Construit && Shader.GetGlobalFloat("_SolConstruire") > 0.99f, () => "le mode construction ne s'ouvre pas"); a.MoveNext();) yield return null;
            int libres = cite.Site.Lots.Count(cite.Libre); if (libres < 100 || libres + cite.Maisons.Count != cite.Site.Lots.Count) throw Faux(libres + " parcelles libres pour " + cite.Site.Lots.Count + " lots");
            if (cite.Site.LibreM2 * 2 < cite.Site.ABatirM2) throw Faux("moins de la moitié du sol est libre : " + cite.Site.LibreM2 + " m² sur " + cite.Site.ABatirM2);
            var dedans = cite.Site.Lots.Where(l => cite.Libre(l) && (l.Quartier == "bourg" || l.Quartier == "terrasse")).ToArray(); if (dedans.Length < 50 || !dedans.Any(l => l.Quartier == "terrasse")) throw Faux("trop peu de parcelles libres dans les murs, ou aucune sous le château : " + dedans.Length);
            // La page des travaux en dit le compte.
            string compte = TexteDuMonde.Nombre(libres); if (poste.Volet.Montree?.Nom != PagesDeLaVille.TRAVAUX || !Rangees(poste).Any(r => r.nom == "Parcelles libres" && r.dits.Contains(compte))) throw Faux("la page des travaux ne dit pas ses " + compte + " parcelles libres : " + Ecrit(poste));
            ville.vue.GetComponent<CameraDeLaCite>().Aller(new Vector3(40, 0, -10), 318, 32, 330, true);
            var m = Montrer(ville); while (m.MoveNext()) yield return null;
            Debug.Log("CAPTURE chambery : " + libres + " parcelles libres, dont " + dedans.Length + " dans les murs ; « " + Ecrit(poste) + " »");
            yield return ville.vue;
        }

        [ScenarioDeCapture("chambery", "4-printemps", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Printemps(Camera camera) => AuJour(130, new Vector3(40, 0, -10), 318, 32, 330);
        [ScenarioDeCapture("chambery", "5-moisson", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Moisson(Camera camera) => AuJour(214, new Vector3(-240, 0, 430), 165, 17, 250);
        [ScenarioDeCapture("chambery", "6-automne", Largeur = 1920, Hauteur = 1080)]
        static IEnumerator Automne(Camera camera) => AuJour(292, new Vector3(120, 0, 330), 330, 14, 190);

        static DateDuMonde DateServie(int port)
        {
            var lue = System.Threading.Tasks.Task.Run(() => { using (var h = new ClientHorloge(port, TimeSpan.FromSeconds(20))) return h.Lire(); }).GetAwaiter().GetResult();
            return lue.Presente ? lue.Donnees.Date : throw Faux(lue.Absence);
        }

        static void Arreter(int port)
        {
            var lue = System.Threading.Tasks.Task.Run(() => { using (var h = new ClientHorloge(port, TimeSpan.FromSeconds(20))) return h.Regler(0); }).GetAwaiter().GetResult();
            if (!lue.Presente || lue.Donnees.JoursParSeconde != 0) throw Faux("l'horloge ne s'arrête pas : " + lue.Absence);
        }

        // Joue le monde jusqu'à ce jour de l'année, une semaine à la fois ; le décor glisse derrière lui et finit à la date servie.
        static IEnumerator AuJour(int jour, Vector3 ou, float lacet, float hauteur, float loin)
        {
            const int SEMAINE = 7; const float PAS_VISIBLE = 0.12f;
            var cite = Cite(); var ville = cite.GetComponent<VilleDeMontagne>(); var poste = cite.GetComponent<PosteDeLaCite>(); var saison = cite.GetComponent<SaisonDeLaCite>() ?? throw Faux("la cité ne suit aucune date");
            if (poste.Construit) Bouton(poste, BarreDeLaCite.BATIR).onClick.Invoke();
            Arreter(cite.port); // les jours de l'épreuve sont comptés : l'horloge n'en joue pas de plus
            long reste = jour - DateServie(cite.port).JourDeLAnnee; if (reste < SEMAINE) throw Faux("le monde est déjà au jour " + (jour - reste)); Saison depart = ville.Ambiance.Actuelle, avant = depart; float pire = 0;
            void Suivre() { var s = ville.Ambiance.Actuelle; pire = Mathf.Max(pire, Mathf.Abs(s.couverture - avant.couverture), Mathf.Abs(s.feuillage - avant.feuillage), Mathf.Abs(s.ciel - avant.ciel), Mathf.Abs(s.verdure - avant.verdure)); avant = s; }
            for (; reste > 0; reste -= SEMAINE)
            {
                var tick = AttentesDeCapture.PousserTick(cite.port, (int)Math.Min(SEMAINE, reste)); for (var a = AttentesDeCapture.Attendre(tick, "la semaine ne se joue pas"); a.MoveNext(); Suivre()) yield return null;
                if (tick.Result.statut != 200) throw Faux("le monde n'avance pas : " + tick.Result.corps);
            }
            var date = DateServie(cite.port); if (date.JourDeLAnnee != jour) throw Faux("le monde est au jour " + date.JourDeLAnnee + " au lieu de " + jour);
            for (var a = AttentesDeCapture.Jusqua(() => Mathf.Abs(saison.Jour - jour) < 0.05f, () => "le décor est au jour " + saison.Jour + ", le monde au jour " + jour); a.MoveNext(); Suivre()) yield return null;
            Saison vue = ville.Ambiance.Actuelle, attendue = Saison.DuJour(jour);
            if (Mathf.Abs(vue.couverture - attendue.couverture) + Mathf.Abs(vue.feuillage - attendue.feuillage) + Mathf.Abs(vue.verdure - attendue.verdure) + Mathf.Abs(vue.moisson - attendue.moisson) > 0.02f) throw Faux("le décor du jour " + jour + " n'est pas le sien");
            if (Mathf.Abs(vue.verdeur - depart.verdeur) + Mathf.Abs(vue.moisson - depart.moisson) + Mathf.Abs(vue.verdure - depart.verdure) < 0.3f) throw Faux("rien n'a changé dans le décor depuis l'étape d'avant");
            var champ = ville.Objets.Where(b => b.passager).ToArray(); int meules = champ.Count(b => b.objet.activeSelf);
            if (champ.Length < 10 || vue.meules <= 0 && meules > 0 || vue.meules >= 1 && meules < champ.Length || vue.meules > 0.1f && meules == 0) throw Faux(meules + " meules dehors sur " + champ.Length + " au jour " + jour);
            if (pire > PAS_VISIBLE) throw Faux("le décor saute de " + pire.ToString("0.00") + " d'une image à l'autre");
            ville.vue.GetComponent<CameraDeLaCite>().Aller(ou, lacet, hauteur, loin, true);
            var m = Montrer(ville); while (m.MoveNext()) yield return null;
            Debug.Log("CAPTURE chambery : jour " + jour + " servi et montré ; neige " + vue.couverture.ToString("0.00") + ", feuilles " + vue.feuillage.ToString("0.00") + ", moisson " + vue.moisson.ToString("0.00") + ", " + meules + " meules dehors ; plus grand pas d'une image à l'autre " + pire.ToString("0.000"));
            yield return ville.vue;
        }

        internal static CiteDeMontagne Cite() => Object.FindFirstObjectByType<CiteDeMontagne>() ?? throw Faux("aucune cité dans la scène « " + SceneManager.GetActiveScene().name + " »");
        // La commande de ce nom, la seule que l'écran montre ; `dans` : là où la chercher, quand le rail et un onglet portent le même nom.
        internal static Button Bouton(PosteDeLaCite poste, string nom, Transform dans = null)
        {
            var tous = (dans ?? poste.Toile.transform).GetComponentsInChildren<Button>(); var choisis = tous.Where(b => b.name == nom).ToArray(); return choisis.Length == 1 ? choisis[0] : throw Faux("« " + nom + " » : " + choisis.Length + " commandes parmi " + string.Join(", ", tous.Select(b => b.name)));
        }

        // Tout ce qu'écrit le volet, de haut en bas ; et ses rangées : leur nom, puis chaque texte qu'elles montrent, ce nom compris.
        internal static string Ecrit(PosteDeLaCite poste) => string.Join(" / ", DefautsDeLEcran.Textes(poste.Volet.Cadre).Select(t => t.text.Replace("\n", " ")));
        internal static List<(string nom, string[] dits)> Rangees(PosteDeLaCite poste) => poste.Volet.Cadre.GetComponentsInChildren<Button>().Where(b => b.transform.Find("Texte") != null && b.transform.parent.name == "Page").Select(b => (b.name, DefautsDeLEcran.Textes(b.transform).Select(t => t.text).ToArray())).ToList();
        // Ce que la page ouverte tait de ces lignes : l'une manque, une autre montre ce que le monde n'a pas dit, ou ni elle ni son infobulle ne disent tout. Nul si tout y est.
        internal static string Tait(PosteDeLaCite poste, IEnumerable<LigneDite> lignes)
        {
            var rangees = poste.Volet.Cadre.GetComponentsInChildren<Button>(); bool vide = true;
            foreach (var l in lignes.Where(l => !l.EnTete))
            {
                vide = false; var rangee = rangees.FirstOrDefault(b => b.name == l.Libelle); if (rangee == null) return "« " + l.Libelle + " » manque : " + Ecrit(poste); var dits = DefautsDeLEcran.Textes(rangee.transform).Select(t => t.text).ToArray(); string bulle = rangee.GetComponent<Infobulle>().Phrase ?? ""; var mesures = l.Mesures.Where(m => !string.IsNullOrEmpty(m)).ToArray();
                if (dits[0] != l.Libelle || dits.Skip(1).Except(mesures).Any()) return "« " + l.Libelle + " » montre « " + string.Join(" | ", dits) + " » au lieu de « " + string.Join(" | ", mesures) + " »";
                foreach (string mot in mesures.Where(m => !dits.Contains(m)).Concat(new[] { l.Note?.Trim('\n'), l.Faute }.Where(m => !string.IsNullOrEmpty(m)))) if (!bulle.Contains(mot)) return "« " + l.Libelle + " » ne dit nulle part « " + mot + " » : « " + bulle + " »";
            }
            return vide ? "aucune ligne à lire" : null;
        }

        // Attend que la cité soit dressée ; une absence s'arrête en disant pourquoi.
        internal static IEnumerator Dressee()
        {
            CiteDeMontagne cite = null;
            for (var a = AttentesDeCapture.Jusqua(() => { cite = Object.FindFirstObjectByType<CiteDeMontagne>(); if (cite != null && cite.Absence != null) throw Faux(cite.Absence); return cite != null && cite.Batie; }, () => "la cité ne se dresse pas (scène « " + SceneManager.GetActiveScene().name + " »)"); a.MoveNext();) yield return null;
        }

        // Pose l'écran devant la caméra de la cité, au format de la photo : celle d'une caméra ne voit pas une toile posée sur
        // l'écran. Attend que le voile se lève et que la caméra se pose. Sans anticrénelage temporel : il mêlerait les lettres à la vue
        // d'avant.
        // Les panneaux se mesurent à l'écran : jusqu'à la photo, la caméra a celui du joueur, pas la fenêtre d'un Unity sans écran. La souris
        // d'une épreuve attend hors de l'écran : là où elle a cliqué, un autre écran montrerait un autre bouton, et une maison sous elle se nommerait sur la photo.
        static RenderTexture ecran;
        internal static IEnumerator Montrer(VilleDeMontagne ville)
        {
            if (ecran == null) ecran = new RenderTexture(1920, 1080, 24) { name = "L'écran du joueur" }; ville.vue.targetTexture = ecran; if (Mouse.current != null) InputSystem.QueueStateEvent(Mouse.current, new MouseState { position = -Vector2.one });
            var poste = ville.GetComponent<PosteDeLaCite>(); var toile = poste.Toile; ville.vue.aspect = 1920f / 1080f; ville.vue.GetUniversalAdditionalCameraData().antialiasing = AntialiasingMode.None;
            toile.renderMode = RenderMode.ScreenSpaceCamera; toile.worldCamera = ville.vue; toile.planeDistance = ville.vue.nearClipPlane + ScenarioAccueil.ECART_DE_PLAN;
            for (var a = AttentesDeCapture.Jusqua(() => !poste.Voilee, () => "le voile ne se lève pas"); a.MoveNext();) yield return null;
            // Une page qui vit se relit quatre fois par seconde, et la liste des affaires en cours à la prochaine lecture du pays : elles ont le temps
            // de se ranger dans cet écran-là. Un pays qui ne se lit plus ne se fait pas attendre.
            float ranges = Time.realtimeSinceStartup + 1; for (int i = 0; i < 40 || Time.realtimeSinceStartup < ranges; i++) yield return null;
            int lu = poste.Ecran.Etat.Version; ranges = Time.realtimeSinceStartup + 4; while (poste.Ecran.Etat.Version == lu && Time.realtimeSinceStartup < ranges) yield return null;
            yield return null;
            Lisible(poste); ville.DetaillerIci(ville.vue.transform.position, ville.vue.fieldOfView);
        }

        // Tout ce que le joueur a sous les yeux se lit en entier : aucune commande muette ou sans icône, aucun texte hors de sa boîte, aucun identifiant du monde ; aucun panneau n'en couvre un autre, ni l'étiquette d'un puits, ni ne sort de
        // l'écran ; et aucune réponse du service ne manque.
        static void Lisible(PosteDeLaCite poste)
        {
            var toile = poste.Toile.transform; // Le bloc du temps se pose sur le bout du bandeau : c'est sa place.
            var cadres = poste.Panneaux.Where(p => p != poste.Ecran.Bandeau.Cadre).Concat(toile.GetComponentsInChildren<RectTransform>().Where(r => r.name == "Étiquette")).ToArray(); if (cadres.Length < 4) throw Faux("trop peu de panneaux à juger : " + string.Join(", ", cadres.Select(r => r.name)));
            var ids = new[] { SAVOIE, poste.Ecran.Partie.Jouable?.Pays.Id }.Where(i => !string.IsNullOrEmpty(i)).ToArray(); var defauts = poste.Ecran.Etat.Manques.Select(m => "une réponse ne se lit pas : " + m).Concat(DefautsDeLEcran.Tous(toile, ids)).Concat(DefautsDeLEcran.Recouvrements(cadres)).Concat(DefautsDeLEcran.HorsDeLEcran(cadres).Select(n => n + " sort de l'écran")).ToArray();
            if (defauts.Length > 0) throw Faux(defauts.Length + " défauts à l'écran : " + string.Join(" ; ", defauts.Take(12)));
        }
    }
}
