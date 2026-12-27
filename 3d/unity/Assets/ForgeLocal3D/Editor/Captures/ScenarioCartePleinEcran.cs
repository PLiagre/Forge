using System;
using System.Collections;
using System.Globalization;
using System.Linq;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace ForgeLocal3D.Captures
{
    // La carte qui prend tout l'écran, branchée au service et photographiée cinq fois, chaque image partant de l'état de la précédente :
    //   1-europe         la France choisie et « Commencer » pressé, puis la vue ramenée à toute la carte : la caméra regarde d'en haut, le nord
    //                    en haut, sur tout l'écran ; l'accueil et le volet sont fermés, « Ma capitale » est là ;
    //   2-france         « Ma capitale » pressé : la vue se pose sur le siège servi, au milieu de la partie libre et à la demi-hauteur du siège ; puis la
    //                    molette recule, sous ce milieu, jusqu'à ce que le nom « France », trop grand de si près, se lise en entier ;
    //   3-province       au plus près : une province, ses lieux lus et aucune figurine de lieu posée ;
    //   4-fiche-ouverte  le temps arrêté, la terre au milieu de la partie libre gardée par le chemin du clic : sa marque, et sa province ouverte au volet,
    //                    lue au service ;
    //   5-fiche-fermee   la croix du volet pressée : il est fermé, la terre relâchée, sa marque ôtée.
    // Chaque scénario vérifie ce qu'il photographie et échoue sinon. Le tick est celui que le service sert, jamais un tick écrit en dur.
    static class ScenarioCartePleinEcran
    {
        const string GROUPE = "carte-plein-ecran", FRANCE = "France", CROIX = "Fermer"; const int LARGEUR = ScenarioAccueil.LARGEUR, HAUTEUR = ScenarioAccueil.HAUTEUR;
        const float TOLERANCE_DU_CENTRE_KM = 5f, TOLERANCE_DE_L_ECHELLE_KM = 0.01f, TOLERANCE_DE_L_ANGLE = 0.01f; const int IMAGES_DE_POSE = 4, CRANS_POUR_LIRE_LE_PAYS = 12;
        const double STABLE_S = 2.5; // le texte de la fiche est récrit une image après la lecture
        static readonly Rect TOUT_L_ECRAN = new Rect(0, 0, 1, 1);

        [ScenarioDeCapture(GROUPE, "1-europe", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator Europe(Camera camera)
        {
            var e = ScenarioAccueil.OuvrirLaCarte(); while (e.MoveNext()) yield return e.Current;
            var (carte, cabinet, guerre) = ScenarioAccueil.Lire();
            for (var a = ScenarioAccueil.Designer(cabinet, guerre, FRANCE); a.MoveNext();) yield return null;
            string maison = cabinet.Accueil.Montree.Id;
            var commencer = ScenarioAccueil.CommencerPuisLancer(cabinet); while (commencer.MoveNext()) yield return commencer.Current;
            Button capitale = Capitale(cabinet);
            for (var a = AttentesDeCapture.Jusqua(() => ScenarioAccueil.Servie(cabinet) == maison && cabinet.Partie.Jouable != null && cabinet.Partie.Maison?.Presente == true && capitale.gameObject.activeInHierarchy,
                () => "après « Commencer » : maison « " + ScenarioAccueil.Servie(cabinet) + " », reçu « " + (cabinet.Partie.Recu?.Erreur ?? cabinet.Partie.Recu?.Absence) + " », « Ma capitale » " + capitale.gameObject.activeInHierarchy); a.MoveNext();) yield return null;
            // Toute la carte, comme au premier jour : la maison servie a posé la vue sur son siège, le joueur la recule.
            carte.Vue.Changer(carte.camera.aspect); carte.Vue.Centrer(carte.Vue.Centre, carte.Vue.DemiMax); carte.Vue.Poser(carte.camera, carte.transform);
            PoserLaToile(carte, cabinet); guerre.SuivreLaVue();
            for (int i = 0; i < IMAGES_DE_POSE; i++) yield return null;
            if (carte.camera.rect != TOUT_L_ECRAN) throw Faux("la caméra de la carte ne prend pas tout l'écran : " + carte.camera.rect);
            if (!Mathf.Approximately(carte.Vue.Echelle, 1f)) throw Faux("la vue n'est pas sur toute la carte : échelle " + carte.Vue.Echelle.ToString("0.###", CultureInfo.InvariantCulture));
            VerifierLeRegardVerticalEtNordEnHaut(carte);
            if (cabinet.Accueil.Ouvert || cabinet.Accueil.Panneau.gameObject.activeSelf) throw Faux("l'accueil reste ouvert");
            if (cabinet.Volet.Montree != null || cabinet.Volet.Cadre.gameObject.activeSelf) throw Faux("le volet est ouvert sans un clic, sur « " + cabinet.Volet.Montree?.Nom + " »");
            if (!capitale.gameObject.activeInHierarchy) throw Faux("« " + CabinetDeCarte.CAPITALE + " » est absent avec une maison servie au siège placé");
            Debug.Log("CAPTURE carte plein écran : toute la carte au tick " + cabinet.Partie.Monde.Donnees.Monde.Tick + ", demi " + carte.Vue.Demi.ToString("0", CultureInfo.InvariantCulture) + " km, maison « " + maison + " »");
            var s = ScenarioAccueil.Stabiliser(cabinet); while (s.MoveNext()) yield return null;
            yield return carte.camera;
        }

        [ScenarioDeCapture(GROUPE, "2-france", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator France(Camera camera)
        {
            var (carte, cabinet, guerre) = ScenarioAccueil.Lire();
            Button capitale = Capitale(cabinet);
            if (!capitale.gameObject.activeInHierarchy) throw Faux("« " + CabinetDeCarte.CAPITALE + " » n'est pas actif");
            capitale.onClick.Invoke();
            PoserLaToile(carte, cabinet); guerre.SuivreLaVue();
            for (int i = 0; i < IMAGES_DE_POSE; i++) yield return null;
            Vector3 siege = carte.PositionSurLaCarte(cabinet.Partie.Maison.Donnees.Siege.Position.Value, 0f).Value;
            var ici = new Vector2(siege.x, siege.z);
            if ((carte.Vue.Vise - ici).magnitude > TOLERANCE_DU_CENTRE_KM) throw Faux("la vue n'est pas sur le siège : elle vise " + carte.Vue.Vise + " pour " + ici);
            if (Mathf.Abs(carte.Vue.Demi - CabinetDeCarte.DEMI_SUR_LE_SIEGE_KM) > TOLERANCE_DE_L_ECHELLE_KM) throw Faux("la demi-hauteur n'est pas celle du siège : " + carte.Vue.Demi + " km pour " + CabinetDeCarte.DEMI_SUR_LE_SIEGE_KM);
            NomCourbe nom = guerre.NomsDesPays.SingleOrDefault(n => n.Texte == FRANCE) ?? throw Faux("« " + FRANCE + " » n'est pas écrit sur la carte");
            string Hors() => string.Join(", ", nom.Compose.Lettres.Select((l, k) => (v: carte.camera.WorldToViewportPoint(carte.transform.TransformPoint(new Vector3(l.Point.x, 0f, l.Point.y))), k))
                .Where(l => l.v.z <= 0f || !carte.Vue.Libre.Contains(l.v)).Select(l => "lettre " + l.k + " " + l.v));
            // Sur le siège, le nom du pays est trop grand et s'efface : le joueur recule d'un cran de molette à la fois, sous le
            // milieu de la partie libre, jusqu'à le lire en entier.
            int crans = 0;
            for (; crans < CRANS_POUR_LIRE_LE_PAYS && (nom.Opacite <= 0f || Hors().Length > 0); crans++)
            {
                carte.Vue.Zoomer(-1f, carte.Vue.Libre.center); carte.Vue.Poser(carte.camera, carte.transform); PoserLaToile(carte, cabinet); guerre.SuivreLaVue();
                for (int i = 0; i < IMAGES_DE_POSE; i++) yield return null;
            }
            string hors = Hors(); if (hors.Length > 0) throw Faux("« " + FRANCE + " » sort de l'image après " + crans + " crans : " + hors);
            if (nom.Opacite <= 0f) throw Faux("« " + FRANCE + " » reste caché après " + crans + " crans de recul (" + nom.CorpsPx.ToString("0.#", CultureInfo.InvariantCulture) + " px)");
            if ((carte.Vue.Vise - ici).magnitude > TOLERANCE_DU_CENTRE_KM) throw Faux("en reculant sous le milieu de la partie libre, la vue a quitté le siège : elle vise " + carte.Vue.Vise);
            Debug.Log("CAPTURE carte plein écran : le siège au tick " + cabinet.Partie.Monde.Donnees.Monde.Tick + ", vue sur " + carte.Vue.Vise + ", demi " + carte.Vue.Demi.ToString("0", CultureInfo.InvariantCulture)
                + " km après " + crans + " crans de recul ; « " + FRANCE + " » à " + nom.CorpsPx.ToString("0", CultureInfo.InvariantCulture) + " px, opacité " + nom.Opacite.ToString("0.##", CultureInfo.InvariantCulture));
            yield return carte.camera;
        }

        [ScenarioDeCapture(GROUPE, "3-province", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator Province(Camera camera)
        {
            var (carte, cabinet, guerre) = ScenarioAccueil.Lire();
            var lieux = carte.GetComponent<LieuxDeCarte>() ?? throw Faux("pas de lieux sur la carte");
            carte.Vue.Zoomer(1000f, carte.Vue.Libre.center); carte.Vue.Poser(carte.camera, carte.transform);
            PoserLaToile(carte, cabinet); guerre.SuivreLaVue();
            for (var a = AttentesDeCapture.Jusqua(() => lieux.Peint && lieux.TexteLegende.Length > LieuxDeCarte.ENTETE.Length,
                () => "lieux peints " + lieux.Peint + ", lecture en vol " + lieux.LectureEnVol); a.MoveNext();) yield return null;
            for (int i = 0; i < IMAGES_DE_POSE; i++) yield return null;
            if (Mathf.Abs(carte.Vue.Demi - VueDeCarte.DEMI_MIN_KM) >= 1e-3f) throw Faux("la vue n'est pas au plus près : demi " + carte.Vue.Demi + " km pour " + VueDeCarte.DEMI_MIN_KM);
            // Les lieux se lisent mais ne posent aucune figurine : leur forme est sur le terrain.
            var posees = carte.GetComponentsInChildren<Transform>(true).Where(t => t.name == "Lieux de la carte" || t.name.StartsWith("Lieu ", StringComparison.Ordinal)).Select(t => t.name).ToArray();
            if (posees.Length > 0) throw Faux("des figurines de lieux sont posées sur la carte : " + string.Join(", ", posees));
            Debug.Log("CAPTURE carte plein écran : la province au tick " + cabinet.Partie.Monde.Donnees.Monde.Tick + ", demi " + carte.Vue.Demi.ToString("0.###", CultureInfo.InvariantCulture) + " km, " + lieux.EnAlerte.Count + " lieux en alerte, aucune figurine de lieu");
            yield return carte.camera;
        }

        [ScenarioDeCapture(GROUPE, "4-fiche-ouverte", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator FicheOuverte(Camera camera)
        {
            var (carte, cabinet, _) = ScenarioAccueil.Lire();
            PoserLaToile(carte, cabinet);
            // Le temps arrêté, comme le joueur qui lit une province : elle suit chaque jour du monde, et ne se fixerait pas sinon.
            var horloge = carte.GetComponent<HorlogeDeCarte>() ?? throw Faux("pas d'horloge sur la carte");
            if (horloge.Lue == null || horloge.Lue.JoursParSeconde != 0) horloge.Basculer();
            for (var a = AttentesDeCapture.Jusqua(() => horloge.Lue != null && horloge.Lue.JoursParSeconde == 0, () => "le temps ne s'arrête pas : " + horloge.Lue?.JoursParSeconde + " jours par seconde"); a.MoveNext();) yield return null;
            Vector2 ici = carte.camera.ViewportToScreenPoint(carte.Vue.Libre.center);
            var fiche = carte.GetComponent<FicheDeCellule>() ?? throw Faux("pas de fiche de cellule sur la carte");
            fiche.Survoler(ici);
            if (fiche.Survolee == null) throw Faux("aucune terre sous le milieu de la partie libre " + ici);
            cabinet.Noter(ici, true, false, false, fiche.Survolee);
            if (!cabinet.Noter(ici, false, true, false, fiche.Survolee)) throw Faux("le clic sur la terre au milieu de la partie libre ne la garde pas");
            if (cabinet.Retenue == null) throw Faux("aucune terre gardée après le clic");
            if (cabinet.Volet.Montree != cabinet.Province.Page || !cabinet.Volet.Cadre.gameObject.activeInHierarchy) throw Faux("la province de la terre " + cabinet.Retenue.CellId + " ne s'ouvre pas au volet, qui montre « " + cabinet.Volet.Montree?.Nom + " »");
            Croix(cabinet);
            if (carte.Marquee != cabinet.Retenue.CellId) throw Faux("la terre gardée n'est pas marquée sur la carte : marque " + carte.Marquee + " pour " + cabinet.Retenue.CellId);
            // La province est lue au service, puis ses textes ne bougent plus.
            var province = cabinet.LectureDeLaProvince; bool Lu() => province.Montree?.CellId == cabinet.Retenue.CellId && province.Absence == null;
            for (var a = AttentesDeCapture.Jusqua(Lu, () => "province non lue : « " + province.Absence + " »"); a.MoveNext();) yield return null;
            string Ecrits() => string.Join("|", cabinet.Volet.Cadre.GetComponentsInChildren<Text>().Select(t => t.text));
            string avant = Ecrits(); double depuis = Time.realtimeSinceStartupAsDouble, fin = depuis + 20;
            while (Time.realtimeSinceStartupAsDouble - depuis < STABLE_S && Time.realtimeSinceStartupAsDouble < fin)
            {
                yield return null; string maintenant = Ecrits();
                if (maintenant != avant) { avant = maintenant; depuis = Time.realtimeSinceStartupAsDouble; }
            }
            if (!Lu() || Time.realtimeSinceStartupAsDouble - depuis < STABLE_S) throw Faux("la page de la province ne se fixe pas : « " + avant + " »");
            Debug.Log("CAPTURE carte plein écran : la terre " + cabinet.Retenue.CellId + " gardée au tick " + cabinet.Partie.Monde.Donnees.Monde.Tick + " ; province de " + province.Montree.Nom + " : « " + avant.Replace("\n", " ") + " »");
            yield return carte.camera;
        }

        [ScenarioDeCapture(GROUPE, "5-fiche-fermee", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator FicheFermee(Camera camera)
        {
            var (carte, cabinet, _) = ScenarioAccueil.Lire();
            if (cabinet.Retenue == null || cabinet.Volet.Montree != cabinet.Province.Page) throw Faux("la province n'est pas ouverte : « 4-fiche-ouverte » n'a pas réussi");
            GestesDeCapture.CliquerAuPointeur(carte.camera, Croix(cabinet));
            PoserLaToile(carte, cabinet);
            for (int i = 0; i < IMAGES_DE_POSE; i++) yield return null;
            if (cabinet.Volet.Montree != null || cabinet.Volet.Cadre.gameObject.activeSelf) throw Faux("le volet reste ouvert après la croix");
            if (cabinet.Retenue != null) throw Faux("la terre " + cabinet.Retenue.CellId + " reste gardée après la croix");
            if (carte.Marquee != null) throw Faux("la terre " + carte.Marquee + " reste marquée après la croix");
            Debug.Log("CAPTURE carte plein écran : la fiche fermée au tick " + cabinet.Partie.Monde.Donnees.Monde.Tick);
            yield return carte.camera;
        }

        static void PoserLaToile(CarteDessinee carte, CabinetDeCarte cabinet) => ScenarioAccueil.PoserLaToile(carte, cabinet);
        static Button Croix(CabinetDeCarte cabinet) => cabinet.Volet.Cadre.GetComponentsInChildren<Button>().SingleOrDefault(b => b.name == CROIX) ?? throw Faux("la croix du volet est absente ou cachée");
        static Button Capitale(CabinetDeCarte cabinet) => cabinet.Ecran.Vue.Clic;

        // La caméra regarde le sol d'aplomb, le nord en haut de l'image, dans le repère de la carte.
        static void VerifierLeRegardVerticalEtNordEnHaut(CarteDessinee carte)
        {
            float regard = Vector3.Angle(carte.camera.transform.forward, carte.transform.TransformDirection(Vector3.down)), haut = Vector3.Angle(carte.camera.transform.up, carte.transform.TransformDirection(Vector3.forward));
            if (regard > TOLERANCE_DE_L_ANGLE) throw Faux("la caméra ne regarde pas à la verticale : " + regard.ToString("0.###", CultureInfo.InvariantCulture) + "° d'écart");
            if (haut > TOLERANCE_DE_L_ANGLE) throw Faux("le nord n'est pas en haut de l'image : " + haut.ToString("0.###", CultureInfo.InvariantCulture) + "° d'écart");
        }

        static InvalidOperationException Faux(string raison) => new InvalidOperationException("carte plein écran : " + raison);
    }
}
