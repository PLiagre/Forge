using System;
using System.Collections;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Net.Http;
using System.Threading.Tasks;
using Forge.Interface;
using Forge.Pont;
using ForgeLocal3D.Captures;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityEngine.UI;

namespace ForgeLocal3D
{
    // La session Unity de l'épreuve de la part.
    //   Unity -batchmode -projectPath 3d/unity -executeMethod ForgeLocal3D.EpreuvePart.Jouer
    //         -forgeEpreuve <rapport.json> -forgeTerre N [-forgePart P] [-forgePartSansConfirmation]
    // Le service tourne déjà, en pause. La session ne le lance ni ne l'arrête, ne touche pas /vitesse, et ne juge rien :
    // un refus de part reste un relevé, puis les trente ticks ont lieu quand même. `-forgePartSansConfirmation` omet
    // seulement le clic final. Codes : 0 observations finies ; 1 session impossible ; 2 arguments, sans rapport.
    [InitializeOnLoad]
    public static class EpreuvePart
    {
        const string Flag = "Forge.Part.Epreuve", CleRapport = Flag + ".Rapport", CleTerre = Flag + ".Terre", ClePart = Flag + ".Part", CleSortie = Flag + ".Sortie";
        const string RAPPORT = "-forgeEpreuve", TERRE = "-forgeTerre", PART = "-forgePart", SANS = "-forgePartSansConfirmation";
        const double ATTENTE_S = 30, STABLE_S = 2.5, VIDANGE_S = 12; // la vidange : sans service, Unity pend sinon à « Cleanup mono »
        const int TICKS = 30, DEFAUT = 50, MAX = 60;

        [Serializable] public class Rapport
        {
            public long terre = -1, tick_avant = -1, tick_apres_choix = -1, tick_apres = -1;
            public int part_demandee_pct = -1, curseur_pct = -1, ticks_part = -1, maison_statut = -1;
            public string maison = "", intention_json = "", message_ordre = "", panneau = "", maison_json = "", defaut = "";
            public EpreuveChoix.Recu choix = new EpreuveChoix.Recu(), ordre = new EpreuveChoix.Recu();
        }

        static IEnumerator enCours; static Rapport rapport; static int derniere = -1; static double vidange;
        static EpreuvePart() { EditorApplication.update += Tick; }
        static string N(long v) => v.ToString(CultureInfo.InvariantCulture);

        public static void Jouer()
        {
            string chemin = EpreuveChoix.Argument(RAPPORT), erreur = null;
            if (string.IsNullOrEmpty(chemin) || chemin.StartsWith("-")) erreur = RAPPORT + " <rapport.json> manque";
            long? terre = erreur != null ? null : EpreuveChoix.Terre(TERRE, out erreur);
            int? part = erreur != null ? null : Part(out erreur);
            if (erreur != null) { Dire(2, erreur); return; }
            string complet = Path.GetFullPath(Path.Combine(EpreuveChoix.DossierDeLancement(), chemin));
            try { string dossier = Path.GetDirectoryName(complet); if (!string.IsNullOrEmpty(dossier)) Directory.CreateDirectory(dossier); }
            catch (Exception e) { Dire(1, "dossier du rapport : " + e.Message); return; }
            SessionState.SetString(CleRapport, complet);
            SessionState.SetString(CleTerre, terre.Value.ToString(CultureInfo.InvariantCulture));
            SessionState.SetString(ClePart, part.Value.ToString(CultureInfo.InvariantCulture));
            EditorSceneManager.OpenScene(CarteBuilder.Chemin); SessionState.SetBool(Flag, true); EditorApplication.EnterPlaymode();
        }

        // Absente : 50, le défaut du curseur. Présente sans entier de 0 à 60 : ce n'est pas une absence, c'est une faute.
        static int? Part(out string erreur)
        {
            erreur = null; string[] a = Environment.GetCommandLineArgs(); int i = Array.IndexOf(a, PART);
            if (i < 0) return DEFAUT;
            if (i + 1 >= a.Length || a[i + 1].StartsWith("-")) { erreur = PART + " : valeur absente"; return null; }
            if (!int.TryParse(a[i + 1], NumberStyles.None, CultureInfo.InvariantCulture, out int p) || p < 0 || p > MAX)
            { erreur = PART + " : attendu un entier de 0 à " + MAX + ", reçu « " + a[i + 1] + " »"; return null; }
            return p;
        }

        static void Dire(int code, string message) { Debug.LogError("EPREUVE_PART : " + message); EditorApplication.Exit(code); }

        static void Tick()
        {
            int sortie = SessionState.GetInt(CleSortie, -1);
            if (sortie >= 0 && !EditorApplication.isPlayingOrWillChangePlaymode)
            {
                if (vidange == 0) vidange = EditorApplication.timeSinceStartup + VIDANGE_S;
                if (EditorApplication.timeSinceStartup < vidange) return;
                SessionState.EraseInt(CleSortie); CitadelEditorBridge.Finish(sortie); return;
            }
            if (!SessionState.GetBool(Flag, false) || !Application.isPlaying || derniere == Time.frameCount) return;
            derniere = Time.frameCount;
            if (enCours == null)
            {
                rapport = new Rapport {
                    terre = long.Parse(SessionState.GetString(CleTerre, "-1"), CultureInfo.InvariantCulture),
                    part_demandee_pct = int.Parse(SessionState.GetString(ClePart, "-1"), CultureInfo.InvariantCulture),
                };
                enCours = Seance(rapport);
            }
            try { if (enCours.MoveNext()) return; }
            catch (Exception e) { Debug.LogException(e); if (rapport.defaut == "") rapport.defaut = e.GetBaseException().Message; }
            int code = rapport.defaut == "" ? 0 : 1; SessionState.SetBool(Flag, false); enCours = null;
            try
            {
                string chemin = SessionState.GetString(CleRapport, "");
                File.WriteAllText(chemin, JsonUtility.ToJson(rapport, true));
                Debug.Log("EPREUVE_PART " + chemin + " : terre " + N(rapport.terre) + ", part " + rapport.part_demandee_pct + ", curseur " + rapport.curseur_pct
                    + ", ticks " + N(rapport.tick_avant) + "/" + N(rapport.tick_apres_choix) + "/" + N(rapport.tick_apres) + " (" + rapport.ticks_part + ")"
                    + ", choix " + rapport.choix.statut + ", ordre " + rapport.ordre.statut + (code == 0 ? "" : " ; défaut : " + rapport.defaut));
            }
            catch (Exception e) { Debug.LogException(e); code = 1; }
            SessionState.SetInt(CleSortie, code); EditorApplication.ExitPlaymode();
        }

        static IEnumerator Seance(Rapport r)
        {
            CarteDessinee[] cartes = UnityEngine.Object.FindObjectsByType<CarteDessinee>(FindObjectsSortMode.None);
            if (cartes.Length != 1) throw new InvalidOperationException("CarteDessinee : attendu 1, observé " + cartes.Length);
            CarteDessinee carte = cartes[0]; int port = carte.port; CabinetDeCarte cabinet = null;
            for (var e = AttentesDeCapture.Jusqua(() => (cabinet = carte.GetComponent<CabinetDeCarte>()) != null && cabinet.Ecran != null && cabinet.Volet != null && carte.GetComponents<PassageALaCapitale>().Length == 1,
                () => "carte incomplète, scène " + SceneManager.GetActiveScene().name); e.MoveNext();) yield return null;
            Transform toile = cabinet.Ecran.Toile.transform, volet = cabinet.Volet.Cadre;
            // Cette session seule reste sur la carte, même au Zab. Le passage livré au joueur n'est pas modifié.
            carte.GetComponent<PassageALaCapitale>().enabled = false;
            for (var e = AttentesDeCapture.Jusqua(() => AttentesDeCapture.LecturePrete(cabinet.Partie), () => "cabinet : " + AttentesDeCapture.Dire(cabinet.Partie)); e.MoveNext();) yield return null;
            LecturePartie partie = cabinet.Partie; r.tick_avant = partie.Monde.Donnees.Monde.Tick;
            FicheJouable fiche = partie.Jouables.Donnees.Fiches.FirstOrDefault(f => f.Id == "seigneurie-" + N(r.terre)) ?? throw new InvalidOperationException("terre " + N(r.terre) + " absente des fiches servies");
            for (var e = AttentesDeCapture.Jusqua(() => Actif(toile, fiche.Pays.Nom), () => "bouton « " + fiche.Pays.Nom + " » inactif"); e.MoveNext();) yield return null;
            Bouton(toile, fiche.Pays.Nom).onClick.Invoke(); yield return null;
            if (cabinet.Accueil.Montree?.Id != fiche.Id || !Actif(toile, AccueilDuPays.COMMENCER)) throw new InvalidOperationException("« " + AccueilDuPays.COMMENCER + " » inactif pour " + fiche.Pays.Nom);
            // Le choix part sans « Commencer », qui lancerait le temps : la séance pousse elle-même chaque jour.
            for (var e = AttentesDeCapture.Attendre(partie.Choisir(fiche.Id), "choix de " + fiche.Pays.Nom); e.MoveNext();) yield return null;
            if (partie.Recu == null) throw new InvalidOperationException("reçu du choix absent");
            r.choix = EpreuveChoix.Relever(partie.Recu);
            if (!partie.Recu.Acceptee) throw new InvalidOperationException("choix de " + fiche.Nom + " refusé : " + r.choix.raison);
            Task<(int statut, string corps)> un = AttentesDeCapture.PousserTick(port);
            for (var e = AttentesDeCapture.Attendre(un, "POST /tick?n=1"); e.MoveNext();) yield return null;
            if (un.Result.statut != 200) throw new InvalidOperationException("POST /tick?n=1 a rendu " + un.Result.statut + " : " + un.Result.corps);
            for (var e = AttentesDeCapture.Jusqua(() => Publiee(partie) && cabinet.Ecran.Etat.Comptes != null && SceneManager.GetActiveScene().name == OuvertureDeLaCarte.SCENE,
                () => "maison ou comptes indisponibles, scène " + SceneManager.GetActiveScene().name + " : " + (partie.Maison == null ? "maison non lue" : partie.Maison.Absence ?? partie.Monde?.Donnees.MaisonDuJoueur ?? "absente")); e.MoveNext();) yield return null;
            Task<Lecture<MondeAvecMaisonLu>> apresChoix = AttentesDeCapture.LireMonde(port);
            for (var e = AttentesDeCapture.Attendre(apresChoix, "lecture /monde après le choix"); e.MoveNext();) yield return null;
            if (apresChoix.Result == null || !apresChoix.Result.Presente || string.IsNullOrEmpty(apresChoix.Result.Donnees.MaisonDuJoueur))
                throw new InvalidOperationException("maison non publiée : " + (apresChoix.Result == null ? "aucune lecture" : apresChoix.Result.Absence));
            r.tick_apres_choix = apresChoix.Result.Donnees.Monde.Tick; r.maison = apresChoix.Result.Donnees.MaisonDuJoueur;
            // La page de l'économie, son curseur, puis « Fixer la part », qui ne paraît que si la part voulue n'est pas la part servie.
            cabinet.Volet.Ouvrir(PagesDuPays.ECONOMIE, PagesDuPays.RESERVES); yield return null;
            Slider curseur = volet.GetComponentsInChildren<Slider>().FirstOrDefault(s => s.transform.parent.name == PagesDuPays.PART) ?? throw new InvalidOperationException("curseur de part absent de la page « " + PagesDuPays.ECONOMIE + " », à l'onglet « " + PagesDuPays.RESERVES + " »");
            curseur.value = r.part_demandee_pct; yield return null; r.curseur_pct = Mathf.RoundToInt(curseur.value);
            var depot = cabinet.Ecran.Main.Depot; r.intention_json = IntentionsDuPays.FixerLaPart(r.maison, r.curseur_pct);
            if (!Environment.GetCommandLineArgs().Contains(SANS))
            {
                for (var e = AttentesDeCapture.Jusqua(() => Actif(volet, PagesDuPays.FIXER), () => "« " + PagesDuPays.FIXER + " » inactif pour " + r.curseur_pct + " %"); e.MoveNext();) yield return null;
                Bouton(volet, PagesDuPays.FIXER).onClick.Invoke();
                for (var e = AttentesDeCapture.Jusqua(() => depot.Recu != null && !depot.EnVol, () => "reçu de part absent : « " + depot.Dit + " »"); e.MoveNext();) yield return null;
                r.intention_json = depot.Envoye; yield return null;
            }
            r.ordre = EpreuveChoix.Relever(depot.Recu); r.message_ordre = depot.Dit ?? "";
            // Une absence n'est pas un refus : 400 ou 409 poursuivent les trente ticks ; la réponse HTTP manquante se déclare.
            if (depot.Recu != null && !depot.Recu.Presente) { r.defaut = depot.Recu.Absence; yield break; }
            // Chaque confirmation publie le compteur. Le rapport n'est écrit qu'une fois les envois arrêtés.
            var stop = new System.Threading.CancellationTokenSource();
            r.ticks_part = 0; var boucle = Task.Run(() => Pousser(port, TICKS, r, stop.Token));
            for (double fin = Time.realtimeSinceStartupAsDouble + ATTENTE_S * TICKS; !boucle.IsCompleted && Time.realtimeSinceStartupAsDouble <= fin;) yield return null;
            stop.Cancel(); while (!boucle.IsCompleted) yield return null; stop.Dispose();
            if (boucle.IsFaulted) throw new InvalidOperationException("trente ticks : " + (boucle.Exception == null ? boucle.Status.ToString() : boucle.Exception.GetBaseException().Message));
            r.ticks_part = boucle.Result.faits;
            if (boucle.Result.echec != null) throw new InvalidOperationException(boucle.Result.echec);
            Task<Lecture<MondeAvecMaisonLu>> fini = AttentesDeCapture.LireMonde(port);
            for (var e = AttentesDeCapture.Attendre(fini, "lecture /monde après la part"); e.MoveNext();) yield return null;
            if (fini.Result == null || !fini.Result.Presente) throw new InvalidOperationException("/monde après la part : " + (fini.Result == null ? "aucune lecture" : fini.Result.Absence));
            r.tick_apres = fini.Result.Donnees.Monde.Tick; string jour = TexteDuMonde.Date(fini.Result.Donnees.Monde.Date);
            // Ce que la page écrit au dernier jour, relevé dans la forme que le juge lit : la part, sa date, puis le grenier matière par matière.
            for (double fin = Time.realtimeSinceStartupAsDouble + ATTENTE_S; Time.realtimeSinceStartupAsDouble < fin && cabinet.Ecran.Temps.DateEcrite != jour;) yield return null;
            for (double fin = Time.realtimeSinceStartupAsDouble + STABLE_S; Time.realtimeSinceStartupAsDouble < fin;) yield return null;
            r.panneau = Releve(cabinet, volet);
            Task<(int statut, string corps, string panne)> lu = Task.Run(() => CorpsMaison(port, r.maison));
            for (var e = AttentesDeCapture.Jusqua(() => lu.IsCompleted, () => "GET /maison?id=" + r.maison); e.MoveNext();) yield return null;
            if (lu.Result.panne != null) { r.defaut = lu.Result.panne; yield break; }
            r.maison_statut = lu.Result.statut; r.maison_json = lu.Result.corps ?? "";
        }

        static bool Publiee(LecturePartie p) => p.Monde != null && p.Monde.Presente && !string.IsNullOrEmpty(p.Monde.Donnees.MaisonDuJoueur) && p.Maison != null && p.Maison.Presente && p.Maison.Donnees.Id == p.Monde.Donnees.MaisonDuJoueur;
        static bool Actif(Transform racine, string nom) { Button b = Trouver(racine, nom); return b != null && b.interactable; }
        static Button Bouton(Transform racine, string nom) => Trouver(racine, nom) ?? throw new InvalidOperationException("bouton « " + nom + " » absent");
        static Button Trouver(Transform racine, string nom)
        {
            Button[] t = racine.GetComponentsInChildren<Button>(true).Where(b => b.name == nom).ToArray();
            if (t.Length > 1) throw new InvalidOperationException(t.Length + " boutons « " + nom + " »");
            return t.Length == 1 ? t[0] : null;
        }
        // Ce que l'écran écrit au bout de cette rangée de la page ; vide s'il ne l'écrit pas.
        static string Ecrit(Transform page, string rangee) => page.GetComponentsInChildren<Text>().Where(t => t.name == "Valeur" && t.transform.parent.name == rangee).Select(t => t.text).SingleOrDefault() ?? "";
        static string Releve(CabinetDeCarte cabinet, Transform volet) => "Prélèvement : " + Ecrit(volet, PagesDuPays.PART) + " · relevé au " + cabinet.Ecran.Temps.DateEcrite + "\nGrenier : nourriture : " + Ecrit(volet, PagesDuPays.GRENIER);
        // Un 200 dont le corps nomme un tick confirme l'exécution et publie le compteur. L'arrêt empêche l'envoi suivant.
        static (int faits, string echec) Pousser(int port, int nombre, Rapport r, System.Threading.CancellationToken stop)
        {
            int faits = 0;
            for (int i = 0; i < nombre; i++)
            {
                if (stop.IsCancellationRequested) return (faits, "envois arrêtés après " + faits + " ticks confirmés");
                try
                {
                    var rep = AttentesDeCapture.PousserTick(port).GetAwaiter().GetResult();
                    if (rep.statut != 200 || rep.corps.IndexOf("\"tick\":", StringComparison.Ordinal) < 0)
                        return (faits, "POST /tick?n=1 a rendu " + rep.statut + " : " + rep.corps);
                }
                catch (Exception e) { return (faits, "POST /tick?n=1 : " + e.GetBaseException().Message); }
                r.ticks_part = ++faits;
            }
            return (faits, null);
        }
        // Le corps intégral. Une coupure garde le statut -1 et sa cause, jamais un panier inventé.
        static (int statut, string corps, string panne) CorpsMaison(int port, string id)
        {
            try
            {
                using (var http = new HttpClient { Timeout = TimeSpan.FromSeconds(ATTENTE_S) })
                using (var reponse = http.GetAsync("http://127.0.0.1:" + port + "/maison?id=" + Uri.EscapeDataString(id)).GetAwaiter().GetResult())
                {
                    byte[] octets = reponse.Content.ReadAsByteArrayAsync().GetAwaiter().GetResult();
                    return ((int)reponse.StatusCode, System.Text.Encoding.UTF8.GetString(octets), null);
                }
            }
            catch (Exception e) { return (-1, "", "GET /maison?id=" + id + " : " + e.GetBaseException().Message); }
        }
    }
}
