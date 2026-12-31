using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;
using Object = UnityEngine.Object;

namespace ForgeLocal3D.Captures
{
    // Les cinq modes de la carte, choisis chacun d'un clic de pointeur sur son bouton à l'écran, contre le vrai service, en 1920 × 1080 :
    //   1-politique     la France choisie et « Commencer » pressé, le monde en pause, une caserne commandée dans la capitale (l'intention du
    //                   joueur), la vue sur toute l'Europe : les pays, leurs noms, et aucune légende ;
    //   2-relief        le terrain nu : chaque terre à la teinte de sa classe de relief servie, aucune au pigment d'un pays, aucun nom de pays ;
    //   3-population    du clair au foncé : la terre la plus peuplée est plus foncée que la moins peuplée ;
    //   4-vivres        puis « Ma capitale » pressé : la vue sur Paris, où les flèches des lieux vers le siège se voient ;
    //   5-guerres       la France déclare la guerre au plus peuplé des pays que le monde lui laisse attaquer, les jours passent jusqu'à ce que la caserne ouvre la levée, et la
    //                   France lève une armée (les intentions du joueur) ; la vue revient sur l'Europe : seuls les pays que `/guerres`
    //                   dit en guerre gardent leur couleur, l'armée se voit, et la légende dit les sièges, ou qu'il n'y en a aucun ;
    //   6-ma-capitale   la carte politique de nouveau, puis « Ma capitale » : la vue sur le siège ;
    //   7-au-plus-loin  la molette jusqu'au bout : les quatre coins de l'écran tombent sur le sol, dans le cadre de la carte ;
    //   8-bord-de-l-anatolie  la vue centrée sur la coupe de l'est de l'Anatolie : du papier d'atlas au-delà de la coupe, de la terre en deçà.
    // Chaque image vérifie ce qu'elle montre et échoue sinon : le bouton du mode enfoncé, et lui seul ; la légende du mode, une échelle de
    // trois étiquettes, datée du jour que le service sert ; la caméra qui ne bouge pas quand le mode change ; aucune figurine de lieu sur
    // la carte. Le tick est celui que le service sert, jamais écrit en dur.
    static class ScenarioModesDeCarte
    {
        const string GROUPE = "modes-de-carte", FRANCE = "France";
        const int LARGEUR = 1920, HAUTEUR = 1080, IMAGES_DE_POSE = 6;
        const double STABLE_S = 2.5; // les textes du cabinet sont récrits une image après la lecture
        const float TOLERANCE_DU_CENTRE_KM = 5f;
        // La coupe de l'est de l'Anatolie : son milieu tombe dans ce rectangle d'EPSG:3035 (mètres), et la vue s'y cadre sur 180 km de demi-hauteur ;
        // le papier et la terre se comptent sur une grille de l'écran, chacun pour au moins une part des points.
        internal const double ANATOLIE_X_MIN = 6340000, ANATOLIE_X_MAX = 6520000, ANATOLIE_Y_MIN = 1880000, ANATOLIE_Y_MAX = 2440000;
        const float DEMI_DU_BORD_KM = 180f, DEMI_D_UNE_FOIRE_KM = 260f, PART_MIN_DE_LA_GRILLE = 0.05f; const int PAS_DE_LA_GRILLE_PX = 80;
        // La levée de la photo des guerres : la caserne s'attend par paquets de jours, au plus `JOURS_MAX_DE_LA_CASERNE` ; puis une
        // armée d'au plus `HOMMES_LEVES` hommes, avec des vivres pour `JOURS_DE_VIVRES` jours, au plus une part du grain libre servi.
        const int PAQUET_DE_JOURS = 8, JOURS_MAX_DE_LA_CASERNE = 80; const long HOMMES_LEVES = 3000; const double JOURS_DE_VIVRES = 30, PART_DU_GRAIN = 0.5;
        static readonly TimeSpan DELAI_DU_SERVICE = TimeSpan.FromSeconds(30);
        // `n` jours poussés au service, hors du fil de l'éditeur.
        static IEnumerator Pousser(int port, int n)
        {
            string url = "http://127.0.0.1:" + port.ToString(CultureInfo.InvariantCulture) + "/tick?n=" + n.ToString(CultureInfo.InvariantCulture);
            var appel = System.Threading.Tasks.Task.Run(() =>
            {
                using (var http = new System.Net.Http.HttpClient { Timeout = DELAI_DU_SERVICE }) using (var corps = new System.Net.Http.ByteArrayContent(new byte[0]))
                using (var reponse = http.PostAsync(url, corps).GetAwaiter().GetResult()) return (int)reponse.StatusCode;
            });
            for (var e = AttentesDeCapture.Attendre(appel, "POST " + url); e.MoveNext();) yield return null;
            if (appel.Result != 200) throw Faux("POST " + url + " a rendu " + appel.Result);
        }

        [ScenarioDeCapture(GROUPE, "1-politique", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator Politique(Camera camera)
        {
            var e = ScenarioAccueil.OuvrirLaCarte(); while (e.MoveNext()) yield return e.Current;
            var (carte, cabinet, guerre) = ScenarioAccueil.Lire();
            for (var a = ScenarioAccueil.Designer(cabinet, guerre, FRANCE); a.MoveNext();) yield return null;
            string maison = cabinet.Accueil.Montree.Id;
            // Le pays pris, le monde reste en pause : la date servie ne bouge plus pendant les photos.
            for (var d = ScenarioAccueil.Commencer(cabinet); d.MoveNext();) yield return d.Current;
            for (var a = AttentesDeCapture.Jusqua(() => Capitale(cabinet).gameObject.activeInHierarchy, () => "« " + CabinetDeCarte.CAPITALE + " » ne paraît pas avec la maison « " + maison + " »"); a.MoveNext();) yield return null;
            // La caserne de la capitale, commandée dès le départ par l'intention du joueur : la photo des guerres lèvera une armée quand elle sera achevée.
            var siege = cabinet.Partie.Maison.Donnees.Siege; if (siege?.CellId == null) throw Faux("la maison servie n'a pas de capitale");
            GestesDeCapture.Deposer(carte.port, "{\"type\":\"batir_dans_une_province\",\"maison\":\"" + maison + "\",\"cell\":" + siege.CellId.Value.ToString(CultureInfo.InvariantCulture) + ",\"nature\":\"caserne\"}");
            var t = ToutLEurope(carte, cabinet, guerre); while (t.MoveNext()) yield return null;
            var calques = Calques(carte);
            if (calques.Mode != ModeDeCarte.Politique) throw Faux("la carte ne s'ouvre pas sur le mode Politique : " + calques.Mode);
            // Chaque bouton montre l'icône de son mode.
            foreach (ModeDeCarte mode in Enum.GetValues(typeof(ModeDeCarte)))
            {
                var bouton = calques.Legende.BoutonDu(mode); if (!bouton.Icone.gameObject.activeInHierarchy || bouton.Icone.texture != SocleInterface.Planche(LegendeDeCarte.Planche(mode))) throw Faux("« " + mode + " » ne montre pas son icône");
            }
            var c = Choisir(ModeDeCarte.Politique, () => "Le pays de chaque terre."); while (c.MoveNext()) yield return null;
            if (!carte.PaysMontres || !guerre.NomsMontres || guerre.NomsDesPays.Count(n => n.Opacite > 0f) == 0) throw Faux("la carte politique ne montre ni frontières ni noms de pays");
            // Les pays se nomment sur la carte : le mode n'a pas de légende, et leurs lisérés se voient.
            SansLegende(carte); SansFigurines(carte);
            if (!carte.LiseresMontres) throw Faux("les lisérés des pays ne se voient pas en mode Politique");
            yield return carte.camera;
        }

        [ScenarioDeCapture(GROUPE, "2-relief", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator Relief(Camera camera)
        {
            var (carte, _, guerre) = ScenarioAccueil.Lire();
            var c = Choisir(ModeDeCarte.Relief, () => "L'altitude du terrain."); while (c.MoveNext()) yield return null;
            if (!carte.TerreCouverte) throw Faux("la teinte du relief ne couvre pas la terre à toute hauteur");
            var relief = new ReliefDesTerres(carte.Lue); var pigments = new HashSet<Color32>(guerre.Terres.Pays.Select(p => (Color32)guerre.CouleurDuPays(p.Id)));
            int peintes = 0;
            foreach (var cellule in carte.Lue.Cellules)
            {
                if (!(carte.TeinteDe(cellule.CellId) is Color teinte)) continue; peintes++;
                if (pigments.Contains(teinte)) throw Faux("la terre " + cellule.CellId + " garde le pigment d'un pays en mode Relief");
                if (!((Color32)teinte).Equals((Color32)relief.Teinte(cellule.CellId))) throw Faux("la terre " + cellule.CellId + " n'a pas la teinte de son relief servi « " + cellule.Relief + " »");
            }
            if (peintes == 0) throw Faux("aucune terre peinte");
            if (carte.PaysMontres || guerre.NomsMontres || guerre.Ecriture.Racine.gameObject.activeInHierarchy) throw Faux("les frontières ou les noms des pays se voient en mode Relief");
            if (carte.LiseresMontres) throw Faux("les lisérés des pays se voient en mode Relief");
            VerifierLEchelle(carte, ModeDeCarte.Relief); SansFigurines(carte);
            Debug.Log("CAPTURE modes de carte : relief sur " + peintes + " terres, " + relief.SansRelief + " sans relief servi");
            yield return carte.camera;
        }

        [ScenarioDeCapture(GROUPE, "3-population", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator Population(Camera camera)
        {
            var (carte, cabinet, guerre) = ScenarioAccueil.Lire();
            var c = Choisir(ModeDeCarte.Population, () => TexteDuMonde.Date(Monde(cabinet).Date)); while (c.MoveNext()) yield return null;
            VerifierLEchelle(carte, ModeDeCarte.Population); SansFigurines(carte); VerifierLesNuances(carte, ModeDeCarte.Population);
            // La densité du bourg de chaque terre (son lieu de rang 0) : ses habitants servis par `/lieux`, divisés par sa surface servie.
            var aires = carte.Lue.Cellules.ToDictionary(x => x.CellId, x => x.AireKm2);
            if (aires.Values.Any(a => !(a > 0))) throw Faux("une terre n'a pas d'aire servie par /carte");
            var lieux = Calques(carte).LieuxLus?.Donnees ?? throw Faux("les lieux servis ne sont pas lus");
            var peintes = lieux.Cellules.Where(x => carte.TeinteDe(x.CellId).HasValue).Select(x => (x.CellId, densite: x.Lieux[0].Population / x.Lieux[0].SurfaceKm2)).ToList();
            var plus = peintes.OrderByDescending(x => x.densite).First(); var moins = peintes.OrderBy(x => x.densite).First();
            float Clair(long cell) => carte.TeinteDe(cell).Value.grayscale;
            if (plus.densite <= moins.densite) throw Faux("échantillon vide : toutes les terres ont la même densité");
            if (!(Clair(plus.CellId) < Clair(moins.CellId))) throw Faux("la terre la plus dense (" + RepartitionHabitants.Densite(plus.densite) + ") n'est pas plus foncée que la moins dense (" + RepartitionHabitants.Densite(moins.densite) + ")");
            if (Calques(carte).Legende.Unite.text != RepartitionHabitants.UNITE) throw Faux("la légende de la population ne dit pas sa densité en « " + RepartitionHabitants.UNITE + " » : « " + Calques(carte).Legende.Unite.text + " »");
            // La densité de quelques pays, toutes leurs terres ensemble : à poser à côté de l'atlas.
            var monde = Monde(cabinet).Cellules.ToDictionary(x => x.CellId, x => x.Population);
            string DuPays(string nom) { var terres = guerre.Terres.Terres.Where(t => t.Pays != null && guerre.Terres.NomDuPays(t.Pays) == nom && monde.ContainsKey(t.CellId)).ToList();
                return terres.Count == 0 ? nom + " sans terre" : nom + " " + RepartitionHabitants.Densite(terres.Sum(t => monde[t.CellId]) / terres.Sum(t => aires[t.CellId])); }
            Debug.Log("CAPTURE modes de carte : densité de " + RepartitionHabitants.Densite(moins.densite) + " à " + RepartitionHabitants.Densite(plus.densite) + " ; "
                + string.Join(", ", new[] { "France", "Lituanie", "Angleterre", "Castille", "Milan", "Mamelouks" }.Select(DuPays)));
            yield return carte.camera;
        }

        [ScenarioDeCapture(GROUPE, "4-vivres", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator Vivres(Camera camera)
        {
            var (carte, cabinet, guerre) = ScenarioAccueil.Lire();
            var c = Choisir(ModeDeCarte.Vivres, () => TexteDuMonde.Date(Monde(cabinet).Date)); while (c.MoveNext()) yield return null;
            VerifierLEchelle(carte, ModeDeCarte.Vivres); SansFigurines(carte); VerifierLesNuances(carte, ModeDeCarte.Vivres);
            // La vue sur la capitale, d'un clic sur « Ma capitale », où les flèches des lieux vers le siège se lisent.
            Cliquer(carte, Capitale(cabinet)); PoserLaToile(carte, cabinet); guerre.SuivreLaVue();
            for (int i = 0; i < IMAGES_DE_POSE; i++) yield return null;
            VerifierLeSiege(carte, cabinet);
            var fleches = carte.GetComponent<FlechesDeCarte>() ?? throw Faux("pas de flèches sur la carte");
            Transform racine = null;
            bool Montrees() => (racine = carte.transform.Find(FlechesDeCarte.RACINE)) != null && racine.gameObject.activeInHierarchy && racine.Cast<Transform>().Any(f => Dans(carte, f.GetComponent<MeshRenderer>().bounds.center));
            for (var a = AttentesDeCapture.Jusqua(() => Montrees() || fleches.TexteLegende.Contains("Aucune flèche"), () => "aucune flèche montrée, et rien ne dit pourquoi : " + fleches.TexteLegende); a.MoveNext();) yield return null;
            var s = Stable(carte); while (s.MoveNext()) yield return null;
            int montrees = racine == null ? 0 : racine.Cast<Transform>().Count(f => Dans(carte, f.GetComponent<MeshRenderer>().bounds.center));
            Debug.Log("CAPTURE modes de carte : vivres sur la capitale, " + montrees + " flèches dans l'image ; « " + Ecrits(carte) + " »");
            yield return carte.camera;
        }

        // Les routes des marchands sur toute l'Europe : celles qui paient la France sont dorées, et chaque foire servie a sa plaque ou cède sa place à une plus grande.
        [ScenarioDeCapture(GROUPE, "4b-commerce", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator Commerce(Camera camera)
        {
            var (carte, cabinet, guerre) = ScenarioAccueil.Lire(); for (var t = ToutLEurope(carte, cabinet, guerre); t.MoveNext();) yield return null;
            for (var c = Choisir(ModeDeCarte.Commerce, () => TexteDuMonde.Date(Monde(cabinet).Date)); c.MoveNext();) yield return null;
            VerifierLEchelle(carte, ModeDeCarte.Commerce); SansFigurines(carte); var calques = Calques(carte); var lu = calques.CommerceLu.Donnees; var (siennes, autres) = calques.Routes.Dessinees;
            if (lu.Maison != cabinet.Partie.Maison.Donnees.Id) throw Faux("les péages marqués sont ceux de « " + lu.Maison + " »"); if (!calques.Routes.Montrees || siennes == 0 || autres == 0) throw Faux(siennes + " routes qui paient et " + autres + " autres se voient");
            if (calques.Foires.Servies == 0 || calques.Foires.Places.Count == 0) throw Faux(calques.Foires.Places.Count + " foires montrées, " + calques.Foires.Servies + " servies");
            Debug.Log("CAPTURE modes de carte : commerce, " + siennes + " tronçons qui paient, " + autres + " autres, " + calques.Foires.Places.Count + " foires montrées sur " + calques.Foires.Servies); yield return carte.camera;
        }

        // De près, sur la foire où passe le plus de marchandises : les routes gardent leur largeur, et la carte leurs noms.
        [ScenarioDeCapture(GROUPE, "4c-commerce-de-pres", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator CommerceDePres(Camera camera)
        {
            var (carte, _, guerre) = ScenarioAccueil.Lire(); var calques = Calques(carte); if (calques.Mode != ModeDeCarte.Commerce) throw Faux("la carte n'est pas en mode Commerce : " + calques.Mode); var foire = calques.CommerceLu.Donnees.Terres.Where(t => t.Foire != null).OrderByDescending(t => t.Florins).First();
            Vector3 ici = carte.PositionSurLaCarte(foire.Foire.Value, 0f).Value; ScenarioAccueil.Viser(carte, guerre, new Vector2(ici.x, ici.z), DEMI_D_UNE_FOIRE_KM); for (int i = 0; i < IMAGES_DE_POSE; i++) yield return null; for (var s = Stable(carte); s.MoveNext();) yield return null;
            if (calques.Foires.Places.Count == 0) throw Faux("la foire du milieu ne se montre pas"); yield return carte.camera;
        }

        [ScenarioDeCapture(GROUPE, "5-guerres", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator Guerres(Camera camera)
        {
            var (carte, cabinet, guerre) = ScenarioAccueil.Lire();
            // Avant toute déclaration, le mode Guerres n'a rien à échelonner : sa légende dit « Aucune armée en campagne », sans échelle. Si le
            // service sert déjà une guerre ou une armée (une IA en a déclaré une), cet état n'existe pas : la vérification est sautée, sans échec.
            for (var a = AttentesDeCapture.Jusqua(() => guerre.Guerres != null, () => "guerres non lues avant la déclaration : " + (guerre.AbsenceDesGuerres ?? "lecture en cours")); a.MoveNext();) yield return null;
            if (guerre.Guerres.Guerres.Count > 0 || guerre.Guerres.Armees.Count > 0)
                Debug.Log("CAPTURE modes de carte : " + guerre.Guerres.Guerres.Count + " guerres et " + guerre.Guerres.Armees.Count + " armées déjà servies avant la déclaration : l'état sans guerre est sauté");
            else
            {
                var avant = Calques(carte); Cliquer(carte, avant.Legende.BoutonDu(ModeDeCarte.Guerres).Clic);
                for (var a = AttentesDeCapture.Jusqua(() => avant.Mode == ModeDeCarte.Guerres && avant.Legende.EchelleMontree == null && avant.Legende.Message.text == BelligerantsDesPays.AUCUNE_ARMEE,
                    () => "sans guerre servie, la légende des guerres dit « " + Ecrits(carte) + " » et non « " + BelligerantsDesPays.AUCUNE_ARMEE + " »"); a.MoveNext();) yield return null;
                SansFigurines(carte);
                // Le mode Politique revient, pour que le choix des guerres plus bas soit un vrai changement de mode.
                Cliquer(carte, avant.Legende.BoutonDu(ModeDeCarte.Politique).Clic);
                for (var a = AttentesDeCapture.Jusqua(() => avant.Mode == ModeDeCarte.Politique, () => "le mode Politique ne revient pas : " + avant.Mode); a.MoveNext();) yield return null;
            }
            // Le joueur déclare la guerre au plus peuplé des pays que le monde lui laisse attaquer, par l'intention que le service attend, puis un jour passe.
            string maison = ScenarioAccueil.Servie(cabinet); var pays = guerre.Terres.Pays.Where(p => p.Maison != null && p.Maison.Id != maison && p.Suzerain == null).OrderByDescending(p => guerre.Terres.HabitantsDu(p.Id)).ToArray(); var terres = guerre.Terres.Terres;
            var recherche = System.Threading.Tasks.Task.Run(() =>
            {
                using (var c = new ClientProvince(carte.port, DELAI_DU_SERVICE))
                    return pays.SelectMany(p => terres.Where(t => t.Maitre == p.Maison.Id).Take(1)).Select(t => c.Lire(t.CellId, maison)).FirstOrDefault(p => p.Presente && p.Donnees.Declaration != null && p.Donnees.Declaration.Refus == null);
            });
            for (var a = AttentesDeCapture.Attendre(recherche, "un pays que la France puisse attaquer"); a.MoveNext();) yield return null;
            var province = recherche.Result?.Donnees ?? throw Faux("le monde ne laisse la France attaquer aucun des " + pays.Length + " pays servis");
            Debug.Log("CAPTURE modes de carte : la guerre se déclare à " + province.Nom + ", « " + province.Declaration.Raison + " »");
            GestesDeCapture.Deposer(carte.port, IntentionsDeGuerre.Declarer(maison, province.Seigneur.Id)); GestesDeCapture.Tick(carte.port);
            for (var a = AttentesDeCapture.Jusqua(() => guerre.Guerres != null && guerre.Guerres.Guerres.Count > 0, () => "aucune guerre servie après la déclaration : " + (guerre.AbsenceDesGuerres ?? "guerres lues vides")); a.MoveNext();) yield return null;
            // Les jours passent par paquets jusqu'à ce que la caserne commandée au départ ouvre la levée, que le devis du service dit.
            Lecture<OrdresDeGuerre> devis = null;
            for (int jours = 0; ; jours += PAQUET_DE_JOURS)
            {
                var lu = System.Threading.Tasks.Task.Run(() => { using (var c = new ClientGuerre(carte.port, DELAI_DU_SERVICE)) return c.LireOrdres(maison, null); });
                for (var a = AttentesDeCapture.Attendre(lu, "lecture du devis de guerre"); a.MoveNext();) yield return null;
                devis = lu.Result;
                if (devis.Presente && devis.Donnees.Levee.Refus == null) break;
                if (jours >= JOURS_MAX_DE_LA_CASERNE) throw Faux("la levée reste fermée après " + jours + " jours : " + (devis.Presente ? devis.Donnees.Levee.Refus : devis.Absence));
                for (var p = Pousser(carte.port, PAQUET_DE_JOURS); p.MoveNext();) yield return null;
            }
            // Le joueur lève une armée par l'intention que le service attend, avec des vivres pour un mois, puis un jour passe.
            var levee = devis.Donnees.Levee; long hommes = Math.Min(IntentionsDeGuerre.Maximum(levee), HOMMES_LEVES);
            if (hommes < 1) throw Faux("la levée est ouverte mais ne donne aucun homme");
            long vivres = (long)Math.Min(levee.GrainLibreKg * PART_DU_GRAIN, hommes * levee.RationKgParHommeParJour * JOURS_DE_VIVRES);
            GestesDeCapture.Deposer(carte.port, IntentionsDeGuerre.Lever(maison, IntentionsDeGuerre.Repartir(levee, hommes), vivres)); GestesDeCapture.Tick(carte.port);
            for (var a = AttentesDeCapture.Jusqua(() => guerre.Guerres != null && guerre.Guerres.Armees.Any(x => x.Maison == maison) && guerre.NombresDesArmees.Count > 0,
                () => "aucune armée de la France servie et dessinée après la levée"); a.MoveNext();) yield return null;
            var t = ToutLEurope(carte, cabinet, guerre); while (t.MoveNext()) yield return null;
            var c = Choisir(ModeDeCarte.Guerres, () => TexteDuMonde.Date(guerre.Guerres.Date)); while (c.MoveNext()) yield return null;
            VerifierLEchelle(carte, ModeDeCarte.Guerres); SansFigurines(carte);
            if (!Calques(carte).Legende.EchelleMontree.Etiquettes.SequenceEqual(new[] { "en guerre", "en paix", "assiégée" })) throw Faux("l'échelle des guerres dit « " + Ecrits(carte) + " », non « en guerre · en paix · assiégée »");
            // Les pays en guerre, lus de `/guerres` : chaque maison ramenée au pays des terres dont elle tient le bourg.
            var enGuerre = new HashSet<string>(guerre.Guerres.Guerres.SelectMany(g => new[] { guerre.PaysDeLaMaison(g.Agresseur), guerre.PaysDeLaMaison(g.Defenseur) }));
            var assiegees = new HashSet<long>(guerre.Guerres.Armees.Where(x => x.Siege != null).Select(x => x.Siege.Value));
            int marquees = 0;
            foreach (var terre in guerre.Terres.Terres)
            {
                if (!(carte.TeinteDe(terre.CellId) is Color teinte) || terre.CellId == cabinet.Retenue?.CellId || assiegees.Contains(terre.CellId)) continue;
                bool marquee = terre.Pays != null && ((Color32)teinte).Equals((Color32)guerre.CouleurDuPays(terre.Pays)) && !((Color32)teinte).Equals((Color32)BelligerantsDesPays.EN_PAIX);
                if (marquee && !enGuerre.Contains(terre.Pays)) throw Faux("la terre " + terre.CellId + " de " + guerre.Terres.NomDuPays(terre.Pays) + ", en paix, est marquée");
                if (!marquee && enGuerre.Contains(terre.Pays)) throw Faux("la terre " + terre.CellId + " de " + guerre.Terres.NomDuPays(terre.Pays) + ", en guerre, n'est pas marquée");
                if (marquee) marquees++;
            }
            if (marquees == 0) throw Faux("aucune terre d'un pays en guerre n'est marquée");
            // Les armées : au moins une servie, chacune dessinée, et au moins une dans l'image. Un échantillon vide échoue.
            int dessinees = guerre.NombresDesArmees.Count, servies = guerre.Guerres.Armees.Count(x => carte.PositionSurLaCarte(x.Point, 0f) != null);
            if (servies == 0) throw Faux("aucune armée servie sur la carte : la photo des guerres ne montrerait pas d'armée");
            if (dessinees != servies) throw Faux(servies + " armées servies sur la carte, " + dessinees + " dessinées");
            var places = new List<Vector3>(); guerre.PlacesDesArmees(carte.camera, places);
            int vues = places.Count(p => carte.camera.pixelRect.Contains(new Vector2(p.x, p.y)));
            if (vues == 0) throw Faux("aucune armée ne se voit dans l'image");
            // Les sièges : l'infobulle du mode compte les terres assiégées, qu'il y en ait ou non.
            var dite = Calques(carte).Dire(ModeDeCarte.Guerres).Lignes.FirstOrDefault(l => l.libelle == "Terres assiégées");
            if (dite.valeur != TexteDuMonde.Nombre(assiegees.Count)) throw Faux("l'infobulle du mode compte « " + dite.valeur + " » terres assiégées, le monde en sert " + assiegees.Count);
            Debug.Log("CAPTURE modes de carte : " + guerre.Guerres.Guerres.Count + " guerres servies, pays en guerre " + string.Join(", ", enGuerre.Select(p => guerre.Terres.NomDuPays(p) ?? p))
                + ", " + marquees + " terres marquées, " + servies + " armées servies, " + dessinees + " dessinées, " + vues + " dans l'image, " + assiegees.Count + " terres assiégées ; "
                + string.Join(" ; ", guerre.Guerres.Armees.Select(CarteDeLaGuerre.Nombre)));
            yield return carte.camera;
        }

        [ScenarioDeCapture(GROUPE, "6-ma-capitale", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator MaCapitale(Camera camera)
        {
            var (carte, cabinet, guerre) = ScenarioAccueil.Lire();
            var c = Choisir(ModeDeCarte.Politique, () => "Le pays de chaque terre."); while (c.MoveNext()) yield return null;
            Cliquer(carte, Capitale(cabinet)); PoserLaToile(carte, cabinet); guerre.SuivreLaVue();
            for (int i = 0; i < IMAGES_DE_POSE; i++) yield return null;
            VerifierLeSiege(carte, cabinet);
            if (Tenus(carte) != ModeDeCarte.Politique.ToString()) throw Faux("« Ma capitale » a changé le mode tenu : « " + Tenus(carte) + " »");
            var s = Stable(carte); while (s.MoveNext()) yield return null;
            SansLegende(carte); SansFigurines(carte);
            yield return carte.camera;
        }

        // La molette jusqu'au bout : toute la carte tient dans la partie libre de l'écran, et les quatre coins de l'écran ont un sol
        // dessiné, le terrain ou sa jupe : au-delà du bord, la mer ou le papier continuent.
        [ScenarioDeCapture(GROUPE, "7-au-plus-loin", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator AuPlusLoin(Camera camera)
        {
            var (carte, cabinet, guerre) = ScenarioAccueil.Lire();
            if (Calques(carte).Mode != ModeDeCarte.Politique) throw Faux("la carte n'est pas en mode Politique : " + Calques(carte).Mode);
            carte.Vue.Zoomer(-1000f, carte.Vue.Libre.center); carte.Vue.Poser(carte.camera, carte.transform);
            PoserLaToile(carte, cabinet); guerre.SuivreLaVue();
            for (int i = 0; i < IMAGES_DE_POSE; i++) yield return null;
            if (!Mathf.Approximately(carte.Vue.Echelle, 1f)) throw Faux("la molette n'a pas mené la vue au plus loin : échelle " + carte.Vue.Echelle.ToString("0.###", CultureInfo.InvariantCulture));
            // Les quatre coins des bornes de la carte, au niveau de la mer, tombent dans la partie libre de l'écran ; le rayon de
            // chaque coin de l'écran touche le sol dessiné, le terrain ou sa jupe.
            int l = carte.camera.pixelWidth - 1, h = carte.camera.pixelHeight - 1; Rect cadre = carte.Cadre, libre = carte.Vue.Libre; const float EPSILON = 1e-3f;
            Rect dessine = carte.Sol.Empreinte;
            foreach (var bout in new[] { new Vector2(cadre.xMin, cadre.yMin), new Vector2(cadre.xMax, cadre.yMin), new Vector2(cadre.xMin, cadre.yMax), new Vector2(cadre.xMax, cadre.yMax) })
            {
                Vector3 f = carte.camera.WorldToViewportPoint(carte.transform.TransformPoint(new Vector3(bout.x, 0f, bout.y)));
                if (f.x < libre.xMin - EPSILON || f.x > libre.xMax + EPSILON || f.y < libre.yMin - EPSILON || f.y > libre.yMax + EPSILON)
                    throw Faux("au plus loin, le coin " + bout + " des bornes de la carte tombe en " + f + " de l'écran, hors de la partie libre " + libre);
            }
            foreach (var coin in new[] { new Vector2(0, 0), new Vector2(l, 0), new Vector2(0, h), new Vector2(l, h) })
            {
                if (!(carte.SolSous(coin) is Vector3 sol)) throw Faux("au plus loin, le coin " + coin + " de l'écran ne tombe sur aucun sol");
                Vector3 local = carte.transform.InverseTransformPoint(sol);
                if (local.x < dessine.xMin - EPSILON || local.x > dessine.xMax + EPSILON || local.z < dessine.yMin - EPSILON || local.z > dessine.yMax + EPSILON)
                    throw Faux("au plus loin, le coin " + coin + " de l'écran tombe en (" + local.x + ", " + local.z + ") km, hors du sol dessiné " + dessine.min + " – " + dessine.max);
            }
            SansFigurines(carte);
            Debug.Log("CAPTURE modes de carte : au plus loin, la carte " + cadre + " tient dans la partie libre " + libre + " et les quatre coins de l'écran ont un sol");
            yield return carte.camera;
        }

        // La vue sur le milieu de la coupe de l'est de l'Anatolie : de l'autre côté, la mer hors de la carte est du papier, en deçà la terre.
        [ScenarioDeCapture(GROUPE, "8-bord-de-l-anatolie", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator BordDeLAnatolie(Camera camera)
        {
            var (carte, cabinet, guerre) = ScenarioAccueil.Lire();
            var terrain = carte.Terrain ?? throw Faux("pas de terrain sur la carte");
            var origine = terrain.Origine; Vector2? milieu = null; float longueur = 0f;
            foreach (Vector4 cote in terrain.Coupes)
            {
                var m = new Vector2((cote.x + cote.z) / 2f, (cote.y + cote.w) / 2f); double x = origine.X + 1000.0 * m.x, y = origine.Y + 1000.0 * m.y;
                float taille = new Vector2(cote.z - cote.x, cote.w - cote.y).magnitude;
                if (x >= ANATOLIE_X_MIN && x <= ANATOLIE_X_MAX && y >= ANATOLIE_Y_MIN && y <= ANATOLIE_Y_MAX && taille > longueur) { milieu = m; longueur = taille; }
            }
            if (milieu == null) throw Faux("aucune coupe de la carte à l'est de l'Anatolie parmi les " + terrain.Coupes.Count + " servies");
            ScenarioAccueil.Viser(carte, guerre, milieu.Value, DEMI_DU_BORD_KM);
            for (int i = 0; i < IMAGES_DE_POSE; i++) yield return null;
            int points = 0, papier = 0, terre = 0, sansSol = 0;
            for (int px = 0; px < carte.camera.pixelWidth; px += PAS_DE_LA_GRILLE_PX)
                for (int py = 0; py < carte.camera.pixelHeight; py += PAS_DE_LA_GRILLE_PX)
                {
                    points++;
                    if (!(carte.SolSous(new Vector2(px, py)) is Vector3 sol)) { sansSol++; continue; }
                    Vector3 local = carte.transform.InverseTransformPoint(sol);
                    if (terrain.HorsCarteEn(local.x, local.z)) papier++; else if (terrain.CelluleEn(local.x, local.z) != 0) terre++;
                }
            Debug.Log("CAPTURE modes de carte : bord de l'Anatolie, coupe de " + longueur.ToString("0.#", CultureInfo.InvariantCulture) + " km centrée en " + milieu.Value + ", " + points + " points de grille, "
                + papier + " sur le papier, " + terre + " sur la terre, " + sansSol + " sans sol");
            if (papier < points * PART_MIN_DE_LA_GRILLE) throw Faux("le papier hors de la carte ne couvre que " + papier + " des " + points + " points de l'écran au bord de l'Anatolie");
            if (terre < points * PART_MIN_DE_LA_GRILLE) throw Faux("la terre ne couvre que " + terre + " des " + points + " points de l'écran au bord de l'Anatolie");
            SansFigurines(carte);
            yield return carte.camera;
        }

        // Le mode choisi d'un clic sur son bouton : il est tenu, et lui seul ; la caméra ne bouge pas ; l'infobulle de la légende dit le
        // texte attendu (la date lue au service, ou ce que le mode montre), jamais une indisponibilité, et rien n'y bouge plus.
        static IEnumerator Choisir(ModeDeCarte mode, Func<string> attendu)
        {
            var (carte, cabinet, guerre) = ScenarioAccueil.Lire(); var calques = Calques(carte);
            Vector3 place = carte.camera.transform.position; Quaternion regard = carte.camera.transform.rotation; Vector2 centre = carte.Vue.Centre; float demi = carte.Vue.Demi;
            Cliquer(carte, calques.Legende.BoutonDu(mode).Clic);
            for (int i = 0; i < IMAGES_DE_POSE; i++) yield return null;
            if (calques.Mode != mode) throw Faux("le clic sur « " + mode + " » ne change pas le mode : " + calques.Mode);
            if (Tenus(carte) != mode.ToString()) throw Faux("boutons tenus : « " + Tenus(carte) + " » pour le mode " + mode);
            if (carte.camera.transform.position != place || carte.camera.transform.rotation != regard || carte.Vue.Centre != centre || carte.Vue.Demi != demi)
                throw Faux("choisir « " + mode + " » a bougé la caméra : centre " + centre + " → " + carte.Vue.Centre + ", demi " + demi + " → " + carte.Vue.Demi);
            // Un mode dont la donnée se lit encore montre la carte politique et le dit : il s'attend disponible, pas seulement choisi.
            string Texte() => calques.Legende.Bulle.Phrase;
            for (var a = AttentesDeCapture.Jusqua(() => calques.Dire(mode).Refus == null && Texte().Contains(attendu()), () => "légende du mode " + mode + " : « " + Texte() + " », attendu « " + attendu() + " »"); a.MoveNext();) yield return null;
            var s = Stable(carte); while (s.MoveNext()) yield return null;
            Debug.Log("CAPTURE modes de carte : " + mode + " au tick " + Monde(cabinet).Tick + " ; « " + Texte().Replace("\n", " | ") + " »");
        }

        static void Cliquer(CarteDessinee carte, Button bouton) => GestesDeCapture.CliquerAuPointeur(carte.camera, bouton);

        // Toute la carte, comme au premier jour : la vue reculée jusqu'à l'Europe entière.
        static IEnumerator ToutLEurope(CarteDessinee carte, CabinetDeCarte cabinet, CarteDeLaGuerre guerre)
        {
            carte.Vue.Changer(carte.camera.aspect); carte.Vue.Centrer(carte.Vue.Centre, carte.Vue.DemiMax); carte.Vue.Poser(carte.camera, carte.transform);
            PoserLaToile(carte, cabinet); guerre.SuivreLaVue();
            for (int i = 0; i < IMAGES_DE_POSE; i++) yield return null;
            if (!Mathf.Approximately(carte.Vue.Echelle, 1f)) throw Faux("la vue n'est pas sur toute la carte : échelle " + carte.Vue.Echelle.ToString("0.###", CultureInfo.InvariantCulture));
        }

        // La légende et son infobulle ne bougent plus pendant STABLE_S.
        static IEnumerator Stable(CarteDessinee carte)
        {
            string Etat() => Ecrits(carte) + "|" + Calques(carte).Legende.Bulle.Phrase;
            string avant = Etat(); double depuis = Time.realtimeSinceStartupAsDouble, fin = depuis + 20;
            while (Time.realtimeSinceStartupAsDouble - depuis < STABLE_S && Time.realtimeSinceStartupAsDouble < fin)
            {
                yield return null; string maintenant = Etat();
                if (maintenant != avant) { avant = maintenant; depuis = Time.realtimeSinceStartupAsDouble; }
            }
        }

        static void VerifierLeSiege(CarteDessinee carte, CabinetDeCarte cabinet)
        {
            Vector3 siege = carte.PositionSurLaCarte(cabinet.Partie.Maison.Donnees.Siege.Position.Value, 0f).Value;
            if ((carte.Vue.Vise - new Vector2(siege.x, siege.z)).magnitude > TOLERANCE_DU_CENTRE_KM) throw Faux("« Ma capitale » ne pose pas la vue sur le siège : elle vise " + carte.Vue.Vise + " pour " + new Vector2(siege.x, siege.z));
        }

        // Aucune figurine de lieu sous la carte : les lieux se lisent sur le terrain.
        static void SansFigurines(CarteDessinee carte)
        {
            var posees = carte.GetComponentsInChildren<Transform>(true).Where(t => t.name == "Lieux de la carte" || t.name.StartsWith("Lieu ", StringComparison.Ordinal)).Select(t => t.name).ToArray();
            if (posees.Length > 0) throw Faux("des figurines de lieux sont posées sur la carte : " + string.Join(", ", posees));
        }

        // La légende du mode est une échelle d'étiquettes non vides (trois, ou une par borne entre deux paliers), aucune ne dit
        // « rouge », et les textes sous l'échelle les montrent.
        static void VerifierLEchelle(CarteDessinee carte, ModeDeCarte mode)
        {
            var legende = Calques(carte).Legende; var echelle = legende.EchelleMontree ?? throw Faux("la légende de « " + mode + " » n'est pas une échelle : « " + Ecrits(carte) + " »");
            int attendues = echelle.Paliers ? echelle.Teintes.Count - 1 : 3;
            if (echelle.Etiquettes.Count != attendues || echelle.Etiquettes.Any(string.IsNullOrWhiteSpace)) throw Faux("l'échelle de « " + mode + " » n'a pas " + attendues + " étiquettes non vides : « " + string.Join(" | ", echelle.Etiquettes) + " »");
            if (echelle.Etiquettes.Any(e => e.IndexOf("rouge", StringComparison.OrdinalIgnoreCase) >= 0)) throw Faux("l'échelle de « " + mode + " » dit « rouge » : « " + string.Join(" | ", echelle.Etiquettes) + " »");
            if (!legende.Echelle.gameObject.activeInHierarchy) throw Faux("l'échelle de « " + mode + " » ne se dessine pas"); if (!legende.Tient()) throw Faux("les étiquettes de « " + mode + " » se touchent : « " + Ecrits(carte) + " »");
            var textes = legende.Etiquettes; if (textes.Count != attendues) throw Faux("l'échelle de « " + mode + " » a " + textes.Count + " textes sous elle, non " + attendues);
            for (int k = 0; k < attendues; k++)
                if (!textes[k].gameObject.activeInHierarchy || textes[k].text != echelle.Etiquettes[k]) throw Faux("l'étiquette " + k + " de « " + mode + " » montre « " + textes[k].text + " » au lieu de « " + echelle.Etiquettes[k] + " »");
        }

        // Le mode Politique n'écrit aucune légende.
        static void SansLegende(CarteDessinee carte) { var l = Calques(carte).Legende; if (l.Cadre.gameObject.activeSelf || l.EchelleMontree != null) throw Faux("la carte politique montre une légende : « " + Ecrits(carte) + " »"); }
        // Ce que la légende montrée écrit, et les modes dont le bouton est tenu.
        static string Ecrits(CarteDessinee carte) => string.Join(" | ", Calques(carte).Legende.Cadre.GetComponentsInChildren<Text>().Select(t => t.text).Where(t => t.Length > 0));
        static string Tenus(CarteDessinee carte) => string.Join(", ", ((ModeDeCarte[])Enum.GetValues(typeof(ModeDeCarte))).Where(m => Calques(carte).Legende.BoutonDu(m).Geste.Choisi));

        // Au moins une cellule a des lieux de teintes différentes : sans cela, le mode peindrait la cellule d'une seule teinte, non lieu par lieu.
        static void VerifierLesNuances(CarteDessinee carte, ModeDeCarte mode)
        {
            if (carte.LiseresMontres) throw Faux("les lisérés des pays se voient en mode " + mode);
            int jugees = 0, nuancees = 0;
            foreach (var cellule in carte.Lue.Cellules)
            {
                var teintes = new HashSet<Color32>();
                for (long rang = 0; carte.TeinteDuLieu(cellule.CellId, rang) is Color teinte; rang++) teintes.Add((Color32)teinte);
                if (teintes.Count == 0) continue;
                jugees++; if (teintes.Count > 1) nuancees++;
            }
            Debug.Log("CAPTURE modes de carte : " + mode + ", " + jugees + " cellules jugées, " + nuancees + " aux lieux de teintes différentes");
            if (nuancees == 0) throw Faux("en mode " + mode + ", aucune des " + jugees + " cellules jugées n'a des lieux de teintes différentes");
        }

        static bool Dans(CarteDessinee carte, Vector3 monde) { Vector3 v = carte.camera.WorldToViewportPoint(monde); return v.z > 0f && v.x >= 0f && v.x <= 1f && v.y >= 0f && v.y <= 1f; }
        static MondeLu Monde(CabinetDeCarte cabinet) => cabinet.Partie?.Monde?.Presente == true ? cabinet.Partie.Monde.Donnees.Monde : throw Faux("monde non lu");
        static CalquesCarte Calques(CarteDessinee carte) => carte.GetComponent<CalquesCarte>() ?? throw Faux("pas de calques sur la carte");
        static string Pays(CarteDeLaGuerre guerre, string nom) => guerre.Terres.Pays.SingleOrDefault(p => p.Nom == nom)?.Id ?? throw Faux("aucun pays servi ne s'appelle « " + nom + " »");
        static Button Capitale(CabinetDeCarte cabinet) => cabinet.Ecran.Vue.Clic;
        static void PoserLaToile(CarteDessinee carte, CabinetDeCarte cabinet) => ScenarioAccueil.PoserLaToile(carte, cabinet);
        static InvalidOperationException Faux(string raison) => new InvalidOperationException("modes de carte : " + raison);
    }
}
