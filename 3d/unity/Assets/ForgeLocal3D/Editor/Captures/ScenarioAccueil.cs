using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityEngine.UI;
using Object = UnityEngine.Object;

namespace ForgeLocal3D.Captures
{
    // L'accueil du jeu sur la carte de 1400, joué par ses boutons et photographié trois fois :
    //   1-accueil                l'accueil ouvert au jour servi, la carte cadrée sur l'Europe où se lisent France, Bohême, Hongrie et
    //                            Castille, la maison en petit sous chaque pays ; la fiche de la Bohême, cliquée sur la carte ;
    //   2-commencer-zab          l'Émirat du Zab pris dans les départs conseillés, « Commencer » pressé, puis le temps lancé ; la carte
    //                            est centrée sur Biskra, et « Entrer dans la ville » est actif ;
    //   3-commencer-sans-ville   le service relancé (un choix ne se défait pas), la France choisie : « Entrer dans la ville » est
    //                            grisé, et son infobulle dit la raison servie.
    // Chaque scénario vérifie ce qu'il photographie et échoue sinon : aucun pays ne s'écrit du nom d'une dynastie servie (« Luxembourg »,
    // « Évreux », « Valois ») ; la Navarre est écrite ; le bouton de
    // la ville a l'état attendu. Le tick est celui que le service sert, jamais un tick écrit en dur.
    // Sans écran, la vue du jeu est petite, et la photo d'une caméra ne voit pas une toile posée sur l'écran : `OuvrirLaCarte` fait rendre la
    // caméra de la carte dans un écran de 1920 × 1080 et pose la toile devant elle, pour que l'interface, les étiquettes, la partie libre et les
    // clics se règlent comme dans le jeu. Les autres scénarios de la carte passent par elle.
    static class ScenarioAccueil
    {
        const long BISKRA = 10103;
        const string ZAB = "seigneurie-6", NOM_DU_ZAB = "Émirat du Zab", FRANCE = "France";
        // Les quatre grands pays cadrés, chacun tenu par une dynastie d'un autre nom ; la Navarre, petite, doit seulement être écrite.
        internal const string VILLE_BATIE = AccueilDuPays.VILLE + " : " + AccueilDuPays.BATIE; // la dernière ligne de la fiche d'un pays dont la ville est bâtie
        static readonly string[] PAYS_LUS = { "France", "Bohême", "Hongrie", "Castille" }, PAYS_ECRITS = { "Navarre" }, MAISONS_INTERDITES = { "Luxembourg", "Évreux", "Valois" };
        internal const float ECART_DE_PLAN = 0.2f; // l'écart de la toile devant le plan proche de la caméra
        internal const int LARGEUR = 1920, HAUTEUR = 1080;
        const float MARGE_DU_CADRE = 1.05f, TOLERANCE_DU_CENTRE_KM = 5f;
        const double STABLE_S = 2.5; // les textes du cabinet sont récrits une image après la lecture

        [ScenarioDeCapture("accueil", "1-accueil", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator Accueil(Camera camera)
        {
            var e = OuvrirLaCarte(); while (e.MoveNext()) yield return e.Current;
            var (carte, cabinet, guerre) = Lire();
            VerifierLesNoms(guerre);
            // La Bohême cliquée sur la carte : sa fiche dit sa maison servie (Luxembourg, qui règne aussi sur le Saint-Empire).
            string boheme = guerre.Terres.Pays.Single(p => p.Nom == "Bohême").Id, maisonDeLaBoheme = guerre.Terres.MaisonDuPays(boheme)?.Nom ?? throw Faux("la Bohême n'a pas de maison servie");
            for (var a = Designer(cabinet, guerre, "Bohême"); a.MoveNext();) yield return null;
            // La fiche compte les habitants de la Bohême, et nomme la maison qui y règne.
            if (!cabinet.Accueil.TexteDeLaFiche.StartsWith(AccueilDuPays.DU_PAYS + " : ", StringComparison.Ordinal)) throw Faux("la fiche de la Bohême ne commence pas par ses habitants : « " + cabinet.Accueil.TexteDeLaFiche + " »");
            string regnante = "Maison " + DossierTerritoire.De(maisonDeLaBoheme); if (!cabinet.Accueil.Panneau.GetComponentsInChildren<Text>().Any(t => t.text == regnante)) throw Faux("la fiche de la Bohême n'écrit pas « " + regnante + " »");
            // Cadrée sur les quatre pays : tous lisibles à la fois, chacun avec sa maison dessous quand elle porte un autre nom.
            var noms = PAYS_LUS.Select(n => guerre.NomsDesPays.Single(x => x.Texte == n)).ToArray();
            // Le cadre tient chaque lettre des quatre noms, avec un corps de marge.
            var lettres = noms.SelectMany(n => n.Compose.Lettres.Select(l => (p: l.Point, c: n.Corps))).ToArray();
            Vector2 min = new Vector2(lettres.Min(l => l.p.x - l.c), lettres.Min(l => l.p.y - l.c)), max = new Vector2(lettres.Max(l => l.p.x + l.c), lettres.Max(l => l.p.y + l.c));
            // Les quatre pays se cadrent dans la partie de l'écran que l'accueil et le bandeau laissent à la carte.
            Rect libre = carte.Vue.Libre; float demi = Mathf.Max((max.y - min.y) / 2f / libre.height, (max.x - min.x) / 2f / (carte.camera.aspect * libre.width)) * MARGE_DU_CADRE;
            Viser(carte, guerre, (min + max) / 2f, demi);
            for (int i = 0; i < 4; i++) yield return null;
            noms = noms.Select(n => guerre.NomLu(n.Pays)).ToArray(); // à cette hauteur, un suzerain se lit au nom de son royaume
            string hors = string.Join(", ", noms.Where(n => n.Compose.Lettres.Any(l => { Vector3 v = carte.camera.WorldToViewportPoint(carte.transform.TransformPoint(new Vector3(l.Point.x, 0f, l.Point.y)));
                return v.z <= 0f || !libre.Contains(v); })).Select(n => n.Texte));
            if (hors.Length > 0) throw Faux("noms hors de la carte visible : " + hors);
            string caches = string.Join(", ", noms.Where(n => n.Opacite <= 0f).Select(n => n.Texte + " (" + n.CorpsPx.ToString("0.#", CultureInfo.InvariantCulture) + " px)"));
            if (caches.Length > 0) throw Faux("noms cachés sur le cadre de l'Europe (demi " + demi.ToString("0", CultureInfo.InvariantCulture) + " km) : " + caches);
            if (guerre.NomsDesPays.Single(n => n.Texte == "Bohême").Maison?.Texte != maisonDeLaBoheme) throw Faux("la Bohême n'écrit pas sa maison " + maisonDeLaBoheme + " dessous");
            Debug.Log("CAPTURE accueil : tick " + cabinet.Partie.Monde.Donnees.Monde.Tick + ", " + guerre.NomsDesPays.Count + " pays nommés, demi " + demi.ToString("0", CultureInfo.InvariantCulture) + " km ; "
                + string.Join(", ", noms.Select(n => n.Texte + " " + n.CorpsPx.ToString("0", CultureInfo.InvariantCulture) + " px" + (n.Maison == null ? "" : " (" + n.Maison.Texte + " " + n.Maison.CorpsPx.ToString("0", CultureInfo.InvariantCulture) + " px, opacité " + n.Maison.Opacite.ToString("0.##", CultureInfo.InvariantCulture) + ")"))));
            var s = Stabiliser(cabinet); while (s.MoveNext()) yield return null;
            yield return carte.camera;
        }

        [ScenarioDeCapture("accueil", "2-commencer-zab", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator CommencerZab(Camera camera)
        {
            var (carte, cabinet, guerre) = Lire();
            Button zab = cabinet.Accueil.Panneau.GetComponentsInChildren<Button>(true).SingleOrDefault(b => b.name == NOM_DU_ZAB) ?? throw Faux("« " + NOM_DU_ZAB + " » absent des départs conseillés");
            zab.onClick.Invoke();
            for (var a = AttentesDeCapture.Jusqua(() => cabinet.Accueil.Montree?.Id == ZAB && cabinet.Accueil.Commencer.interactable && cabinet.Accueil.TexteDeLaFiche.EndsWith(VILLE_BATIE, StringComparison.Ordinal),
                () => "fiche du Zab : « " + cabinet.Accueil.TexteDeLaFiche + " »"); a.MoveNext();) yield return null;
            var commencer = CommencerPuisLancer(cabinet); while (commencer.MoveNext()) yield return commencer.Current;
            for (var a = AttentesDeCapture.Jusqua(() => Servie(cabinet) == ZAB && cabinet.Partie.Jouable != null && cabinet.Partie.Maison?.Presente == true && cabinet.Ville.Actif,
                () => "après « Commencer » : maison « " + Servie(cabinet) + " », reçu « " + (cabinet.Partie.Recu?.Erreur ?? cabinet.Partie.Recu?.Absence) + " », bouton " + cabinet.Ville.Actif); a.MoveNext();) yield return null;
            var siege = cabinet.Partie.Maison.Donnees.Siege;
            if (siege.CellId != BISKRA || cabinet.Partie.Jouable.Siege.CellId != BISKRA) throw Faux("le siège du Zab n'est pas Biskra (" + siege.CellId + ")");
            Vector3 ici = carte.PositionSurLaCarte(siege.Position.Value, 0f).Value;
            // La vue vise le siège autant que les bords de la carte le permettent : Biskra, au sud, tombe au milieu de la partie libre.
            Vector3 vu = carte.camera.WorldToViewportPoint(carte.transform.TransformPoint(ici)); Vector2 milieu = carte.Vue.Libre.center;
            if (Mathf.Abs(carte.Vue.Vise.x - ici.x) > TOLERANCE_DU_CENTRE_KM || vu.z <= 0f || Mathf.Abs(vu.x - milieu.x) > 0.1f || Mathf.Abs(vu.y - milieu.y) > 0.25f)
                throw Faux("la carte n'est pas centrée sur Biskra : elle vise " + carte.Vue.Vise + " pour " + new Vector2(ici.x, ici.z) + ", à l'image " + vu);
            if (cabinet.Accueil.Panneau.gameObject.activeSelf) throw Faux("l'accueil reste ouvert");
            // Le bandeau garde le nom sous lequel le pays s'est choisi.
            for (var a = AttentesDeCapture.Jusqua(() => cabinet.Ecran.Bandeau.NomEcrit == NOM_DU_ZAB, () => "le bandeau du Zab dit « " + cabinet.Ecran.Bandeau.NomEcrit + " »"); a.MoveNext();) yield return null;
            if (!cabinet.Ville.Phrase.Contains("Biskra, votre capitale.")) throw Faux("l'infobulle du bouton de la ville : « " + cabinet.Ville.Phrase + " »");
            VerifierLesNoms(guerre);
            Debug.Log("CAPTURE accueil : le Zab joue au tick " + cabinet.Partie.Monde.Donnees.Monde.Tick + ", vue sur " + carte.Vue.Vise);
            var s = Stabiliser(cabinet); while (s.MoveNext()) yield return null;
            yield return carte.camera;
        }

        [ScenarioDeCapture("accueil", "3-commencer-sans-ville", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator CommencerSansVille(Camera camera)
        {
            Capture.RelancerLeService();
            var e = OuvrirLaCarte(); while (e.MoveNext()) yield return e.Current;
            var (carte, cabinet, guerre) = Lire();
            for (var a = Designer(cabinet, guerre, FRANCE); a.MoveNext();) yield return null;
            string maison = cabinet.Accueil.Montree.Id;
            var commencer = CommencerPuisLancer(cabinet); while (commencer.MoveNext()) yield return commencer.Current;
            for (var a = AttentesDeCapture.Jusqua(() => Servie(cabinet) == maison && cabinet.Partie.Jouable != null && cabinet.Ville.Bouton.gameObject.activeSelf,
                () => "après « Commencer » : maison « " + Servie(cabinet) + " », reçu « " + (cabinet.Partie.Recu?.Erreur ?? cabinet.Partie.Recu?.Absence) + " »"); a.MoveNext();) yield return null;
            yield return null;
            if (cabinet.Ville.Actif) throw Faux("« Entrer dans la ville » est actif pour la France");
            string raison = cabinet.Partie.Jouable.Ville.Raison;
            if (raison == null || !cabinet.Ville.Phrase.Contains(AccueilDuPays.PhraseDeRaison(raison))) throw Faux("l'infobulle du bouton grisé ne dit pas la raison servie : « " + cabinet.Ville.Phrase + " »");
            VerifierLesNoms(guerre);
            var s = Stabiliser(cabinet); while (s.MoveNext()) yield return null;
            // L'infobulle du bouton grisé, montrée comme au survol.
            MontrerLInfobulle(cabinet, cabinet.Ville.Bouton);
            Debug.Log("CAPTURE accueil : la France (" + maison + ") joue au tick " + cabinet.Partie.Monde.Donnees.Monde.Tick + " ; « " + cabinet.Ville.Phrase + " »");
            for (int i = 0; i < 3; i++) yield return null;
            yield return carte.camera;
        }

        // L'infobulle de cette commande, montrée comme quand la souris la survole en son milieu.
        internal static void MontrerLInfobulle(CabinetDeCarte cabinet, Component commande)
        {
            Canvas.ForceUpdateCanvases(); var toile = cabinet.Ecran.Toile; var coins = new Vector3[4]; ((RectTransform)commande.transform).GetWorldCorners(coins);
            var bulle = commande.GetComponent<Infobulle>()?.Contenu ?? throw Faux("« " + commande.name + " » n'a pas d'infobulle"); Infobulle.Montrer(toile, bulle, RectTransformUtility.WorldToScreenPoint(toile.worldCamera, (coins[0] + coins[2]) / 2f));
        }

        // La vue menée sur ce point du sol (km locaux), au milieu de la partie libre de l'écran ; la toile et les noms suivent.
        internal static void Viser(CarteDessinee carte, CarteDeLaGuerre guerre, Vector2 point, float demi)
        {
            carte.Vue.Changer(carte.camera.aspect); carte.Vue.Centrer(point, demi); carte.Vue.Amener(point, carte.Vue.Libre.center); carte.Vue.Poser(carte.camera, carte.transform);
            PoserLaToile(carte, carte.GetComponent<CabinetDeCarte>()); guerre.SuivreLaVue();
        }

        // La toile juste derrière le plan proche de la caméra, que la vue règle sur sa distance : à reposer chaque fois qu'elle change, sans quoi un recul la
        // laisse devant ce plan, et une approche derrière le sol.
        internal static void PoserLaToile(CarteDessinee carte, CabinetDeCarte cabinet) => cabinet.Ecran.Toile.planeDistance = carte.camera.nearClipPlane + ECART_DE_PLAN;
        static CabinetDeCarte suivi; static void Suivre() { if (suivi != null) PoserLaToile(suivi.GetComponent<CarteDessinee>(), suivi); }

        // Un pays désigné par une de ses terres, comme d'un clic sur la carte ; sa fiche est lue et « Commencer » actif.
        internal static IEnumerator Designer(CabinetDeCarte cabinet, CarteDeLaGuerre guerre, string nom)
        {
            string pays = guerre.Terres.Pays.SingleOrDefault(p => p.Nom == nom)?.Id ?? throw Faux("aucun pays servi ne s'appelle « " + nom + " »"); var accueil = cabinet.Accueil;
            accueil.Designer((guerre.Terres.Terres.FirstOrDefault(t => t.Pays == pays) ?? throw Faux("aucune terre servie n'est à « " + nom + " »")).CellId);
            // « Commencer » s'active une image après la fiche : il s'attend avec elle.
            for (var a = AttentesDeCapture.Jusqua(() => accueil.TexteDuNom == nom && accueil.Montree != null && accueil.TexteDeLaFiche.Length > 0 && !accueil.TexteDeLaFiche.Contains("en lecture") && accueil.Commencer.interactable,
                () => "fiche de « " + nom + " » : « " + accueil.TexteDuNom + " » « " + accueil.TexteDeLaFiche + " », « Commencer » " + (accueil.Commencer.interactable ? "actif" : "inactif : " + accueil.PhraseDeCommencer)); a.MoveNext();) yield return null;
        }

        // La carte ouverte, dessinée, ses pays nommés, la partie et les pays jouables lus ; puis sa caméra rend dans un écran de la taille du jeu, sa toile
        // devant elle, et la partie libre compte l'accueil.
        internal static IEnumerator OuvrirLaCarte()
        {
            SceneManager.LoadScene(OuvertureDeLaCarte.SCENE);
            yield return null;
            for (var e = SuivreLaCarte(true); e.MoveNext();) yield return e.Current;
        }

        // La carte que l'on vient de charger. `accueil` : son accueil est ouvert ; sinon le joueur a déjà son pays, et la partie libre est l'écran entier.
        internal static IEnumerator SuivreLaCarte(bool accueil)
        {
            CarteDessinee carte = null; CabinetDeCarte cabinet = null; CarteDeLaGuerre guerre = null;
            for (var a = AttentesDeCapture.Jusqua(() => (carte = Object.FindFirstObjectByType<CarteDessinee>()) != null && carte.Vue != null && carte.camera != null
                && (cabinet = carte.GetComponent<CabinetDeCarte>()) != null && cabinet.Partie?.Monde?.Presente == true && (cabinet.Partie.Jouables?.Presente == true || !accueil && cabinet.Partie.Maison?.Presente == true)
                && (guerre = carte.GetComponent<CarteDeLaGuerre>()) != null && guerre.Terres != null && guerre.NomsDesPays.Count > 0,
                () => "carte ou accueil non prêts (" + (cabinet == null ? "pas de cabinet" : cabinet.Partie?.Monde?.Absence ?? cabinet.Partie?.Jouables?.Absence ?? (guerre?.AbsenceDesTerres ?? "terres ou noms en attente")) + ")"); a.MoveNext();) yield return null;
            if (cabinet.Accueil.Ouvert != accueil) throw Faux(accueil ? "l'accueil n'est pas ouvert à l'ouverture de la carte" : "l'accueil s'ouvre devant un joueur qui a son pays");
            if (carte.camera.targetTexture == null) carte.camera.targetTexture = new RenderTexture(LARGEUR, HAUTEUR, 24) { name = "Écran de la carte" };
            carte.camera.aspect = (float)LARGEUR / HAUTEUR; var toile = cabinet.Ecran.Toile; toile.renderMode = RenderMode.ScreenSpaceCamera; toile.worldCamera = carte.camera;
            carte.Vue.Changer(carte.camera.aspect); carte.Vue.Poser(carte.camera, carte.transform); suivi = cabinet; Suivre(); Canvas.preWillRenderCanvases -= Suivre; Canvas.preWillRenderCanvases += Suivre;
            if (accueil) for (var a = AttentesDeCapture.Jusqua(() => carte.Vue.Libre.width < 1f, () => "la partie libre ne compte pas l'accueil : " + carte.Vue.Libre); a.MoveNext();) yield return null;
            yield return carte.camera;
        }

        internal static (CarteDessinee, CabinetDeCarte, CarteDeLaGuerre) Lire()
        {
            var carte = Object.FindFirstObjectByType<CarteDessinee>() ?? throw Faux("pas de carte");
            return (carte, carte.GetComponent<CabinetDeCarte>() ?? throw Faux("pas de cabinet"), carte.GetComponent<CarteDeLaGuerre>() ?? throw Faux("pas de carte de la guerre"));
        }

        internal static string Servie(CabinetDeCarte cabinet) => cabinet.Partie?.Monde?.Presente == true ? cabinet.Partie.Monde.Donnees.MaisonDuJoueur : null;

        // « Commencer », pressé comme le joueur : le choix est reçu, un seul jour se joue pour l'appliquer, la maison est servie, et le monde reste en pause.
        internal static IEnumerator Commencer(CabinetDeCarte cabinet)
        {
            var horloge = cabinet.GetComponent<HorlogeDeCarte>() ?? throw Faux("pas d'horloge sur la carte"); for (var a = AttentesDeCapture.Jusqua(() => horloge.Lue != null, () => "l'horloge n'est pas servie : " + horloge.Absence); a.MoveNext();) yield return null;
            if (!horloge.EnPause) throw Faux("le monde ne s'ouvre pas en pause : " + horloge.Lue.JoursParSeconde.ToString("R", CultureInfo.InvariantCulture) + " jours par seconde"); long tick = horloge.Lue.Tick; string maison = cabinet.Accueil.Montree?.Id ?? throw Faux("aucun pays montré à prendre");
            GestesDeCapture.CliquerAuPointeur(cabinet.Ecran.Toile.worldCamera, cabinet.Accueil.Commencer);
            for (var a = AttentesDeCapture.Jusqua(() => cabinet.Partie.Recu?.Acceptee == true, () => "le choix n'est pas reçu : « " + (cabinet.Partie.Recu?.Erreur ?? cabinet.Partie.Recu?.Absence) + " »"); a.MoveNext();) yield return null;
            for (var a = AttentesDeCapture.Jusqua(() => !cabinet.Accueil.Ouvert && Servie(cabinet) == maison && cabinet.Partie.Maison?.Presente == true && cabinet.Partie.Jouable != null && horloge.Lue.Tick > tick,
                () => "après « Commencer » : accueil " + (cabinet.Accueil.Ouvert ? "ouvert" : "fermé") + ", maison « " + Servie(cabinet) + " », tick " + horloge.Lue.Tick); a.MoveNext();) yield return null;
            if (!horloge.EnPause || horloge.Lue.Tick != tick + 1) throw Faux("« Commencer » joue un jour et un seul, puis laisse le monde en pause : du tick " + tick + " au tick " + horloge.Lue.Tick + ", " + horloge.Lue.JoursParSeconde.ToString("R", CultureInfo.InvariantCulture) + " jours par seconde");
        }

        // « Commencer », puis le temps lancé d'un clic sur son bouton.
        internal static IEnumerator CommencerPuisLancer(CabinetDeCarte cabinet)
        {
            for (var c = Commencer(cabinet); c.MoveNext();) yield return c.Current;
            var pause = cabinet.Ecran.Temps.Pause; for (var a = AttentesDeCapture.Jusqua(() => pause.Clic.interactable, () => "le temps ne se lance pas : " + pause.Bulle.Phrase); a.MoveNext();) yield return null;
            GestesDeCapture.CliquerAuPointeur(cabinet.Ecran.Toile.worldCamera, pause.Clic);
        }

        // Les pays de la carte portent leur nom de 1400, jamais celui d'une dynastie servie : la maison d'un pays qui porte un autre
        // nom qu'elle, quand aucun pays servi ne porte ce nom. Les pays attendus sont écrits.
        internal static void VerifierLesNoms(CarteDeLaGuerre guerre)
        {
            var ecrits = new HashSet<string>(guerre.NomsDesPays.Select(n => n.Texte));
            var servis = new HashSet<string>(guerre.Terres.Pays.Select(p => p.Nom).Where(n => n != null));
            var dynasties = new HashSet<string>(guerre.Terres.Pays.Where(p => p.Maison?.Nom != null && p.Maison.Nom != p.Nom && !servis.Contains(p.Maison.Nom)).Select(p => p.Maison.Nom));
            foreach (string interdit in MAISONS_INTERDITES) if (!dynasties.Contains(interdit)) throw Faux("« " + interdit + " » n'est plus une dynastie servie : le contrôle ne prouve plus rien");
            string fautifs = string.Join(", ", ecrits.Where(dynasties.Contains));
            if (fautifs.Length > 0) throw Faux("des noms de dynastie sont écrits comme noms de pays : " + fautifs);
            string manquants = string.Join(", ", PAYS_LUS.Concat(PAYS_ECRITS).Where(p => !ecrits.Contains(p)));
            if (manquants.Length > 0) throw Faux("pays non écrits sur la carte : " + manquants);
        }

        // Les textes de l'accueil et du bouton de la ville ne bougent plus pendant STABLE_S ; la date et les comptes, qui suivent le temps quand il file, n'en sont pas.
        internal static IEnumerator Stabiliser(CabinetDeCarte cabinet)
        {
            var racines = new[] { cabinet.Accueil.Panneau.transform, cabinet.Ville.Bouton.transform };
            string Etat() => string.Join("|", racines.SelectMany(r => r.GetComponentsInChildren<Text>()).Where(t => t.isActiveAndEnabled).Select(t => t.text)) + "|" + cabinet.Ville.Phrase;
            string avant = Etat(); double depuis = Time.realtimeSinceStartupAsDouble, fin = depuis + 20;
            while (Time.realtimeSinceStartupAsDouble - depuis < STABLE_S && Time.realtimeSinceStartupAsDouble < fin)
            {
                yield return null; string maintenant = Etat();
                if (maintenant != avant) { avant = maintenant; depuis = Time.realtimeSinceStartupAsDouble; }
            }
        }

        static InvalidOperationException Faux(string raison) => new InvalidOperationException("accueil : " + raison);
    }
}
