using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace ForgeLocal3D.Captures
{
    // Le survol d'un lieu et le départ du joueur, sur le vrai service (un monde neuf, sans maison du joueur, l'accueil ouvert), photographiés six fois :
    //   1-survol-tournai                  l'infobulle du lieu sous Tournai : le pays d'abord (« Hainaut »), jamais la maison en tête ;
    //   2-survol-avignon                  celle d'Avignon : « États de l'Église » ;
    //   3-survol-pampelune-castillan      un lieu castillan de la terre de Pampelune, trouvé sous un point de l'écran par `LieuSous` : l'infobulle dit « Castille » ;
    //   4-accueil-guyenne                 la fiche de la Guyenne : les habitants du pays, puis ce que tient sa maison, la carte cadrée sur le pays ;
    //   5-choix-navarre                   la Navarre choisie, « Commencer » pressé, le temps jamais lancé : un jour se joue, le pays s'ouvre, l'horloge reste en
    //                                     pause et l'écran écrit sa date ;
    //   6-choix-navarre-plus-tard         au moins cinq secondes plus tard, la date et le tick servis n'ont pas bougé, et l'horloge est toujours en pause.
    // Chaque scénario vérifie ce qu'il photographie et échoue sinon. Aucune cellule n'est écrite en dur : villes, pays et lieux se trouvent par leur nom dans
    // ce que le service sert. Le tick est celui que le service sert. Chaque cadre se tient dans la partie de l'écran que l'interface laisse à la carte
    // (`VueDeCarte.Libre`).
    static class ScenarioSurvolEtDepart
    {
        const string GROUPE = "survol-et-depart", GUYENNE = "Guyenne", NAVARRE = "Navarre", CASTILLE = "Castille";
        const int LARGEUR = ScenarioAccueil.LARGEUR, HAUTEUR = ScenarioAccueil.HAUTEUR;
        const float DEMI_DU_SURVOL_KM = 60f, MARGE_DU_PAYS = 0.12f, BORD = 0.04f; // la marge d'un point au bord de la partie libre, en part de l'écran
        const int GRILLE_DES_LIEUX = 200, IMAGES_DE_POSE = 4;
        const double STABLE_S = 2.5; // les textes se récrivent une image après la lecture
        const double PLUS_TARD_S = 5; static readonly TimeSpan DELAI_DU_SERVICE = TimeSpan.FromSeconds(30);

        // Ce que « 5-choix-navarre » note, et que « 6-choix-navarre-plus-tard » relit.
        static DateDuMonde? dateNotee; static long tickNote = -1; static string texteNote;

        sealed class Texte { public string Valeur; }

        [ScenarioDeCapture(GROUPE, "1-survol-tournai", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator SurvolTournai(Camera camera)
        {
            var e = ScenarioAccueil.OuvrirLaCarte(); while (e.MoveNext()) yield return e.Current;
            var (carte, cabinet, guerre) = ScenarioAccueil.Lire();
            var s = SurvolDuneVille(carte, cabinet, guerre, "Tournai", "Hainaut"); while (s.MoveNext()) yield return null;
            yield return carte.camera;
        }

        [ScenarioDeCapture(GROUPE, "2-survol-avignon", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator SurvolAvignon(Camera camera)
        {
            var (carte, cabinet, guerre) = ScenarioAccueil.Lire();
            var s = SurvolDuneVille(carte, cabinet, guerre, "Avignon", "États de l'Église"); while (s.MoveNext()) yield return null;
            yield return carte.camera;
        }

        [ScenarioDeCapture(GROUPE, "3-survol-pampelune-castillan", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator SurvolPampelune(Camera camera)
        {
            var (carte, cabinet, guerre) = ScenarioAccueil.Lire();
            Cacher(carte, cabinet);
            CelluleDeCarte cellule = null;
            var v = AttendreLaVille(carte, "Pampelune", ville => cellule = ville.cellule); while (v.MoveNext()) yield return null;
            long id = cellule.CellId;
            // Les lieux de la terre que les terres servies donnent à la Castille.
            var castillans = guerre.Terres.AutresPaysDe(id).Where(l => guerre.Terres.NomDuPays(guerre.Terres.PaysDuLieu(id, l.Rang)) == CASTILLE).Select(l => l.Rang).ToArray();
            if (castillans.Length == 0)
                throw Faux("la terre de Pampelune (" + id + ") n'a aucun lieu de « " + CASTILLE + " » : autres pays " + string.Join(", ", guerre.Terres.AutresPaysDe(id).Select(l => l.Rang + " " + guerre.Terres.NomDuPays(l.Pays))));
            var boite = Boite(carte, new[] { cellule });
            Cadrer(carte, guerre, boite);
            for (int i = 0; i < IMAGES_DE_POSE; i++) yield return null;
            // Le lieu castillan est cherché sous les points de l'écran : le premier rang qu'un point rend par `LieuSous`.
            Vector2? ecran = null; long rang = -1; string essais = "";
            foreach (long r in castillans)
            {
                var trouve = ChercherUnPoint(carte, id, r, boite, out int candidats);
                essais += " rang " + r + " : " + candidats + " points de la terre, " + (trouve.HasValue ? "retenu" : "aucun à l'écran") + " ;";
                if (trouve.HasValue) { ecran = trouve; rang = r; break; }
            }
            if (!ecran.HasValue) throw Faux("aucun point de l'écran ne rend un lieu castillan de la terre " + id + " par LieuSous :" + essais);
            var texte = new Texte();
            var s = MontrerLInfobulle(carte, cabinet, guerre, ecran.Value, cellule, rang, "Pampelune, lieu castillan", CASTILLE, texte); while (s.MoveNext()) yield return null;
            Debug.Log("CAPTURE survol-et-depart : lieu " + rang + " de la terre " + id + " (Pampelune), à l'écran " + ecran.Value + " : « " + EnUneLigne(texte.Valeur) + " »");
            yield return carte.camera;
        }

        [ScenarioDeCapture(GROUPE, "4-accueil-guyenne", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator AccueilGuyenne(Camera camera)
        {
            var (carte, cabinet, guerre) = ScenarioAccueil.Lire();
            Cacher(carte, cabinet);
            string pays = guerre.Terres.Pays.SingleOrDefault(p => p.Nom == GUYENNE)?.Id ?? throw Faux("aucun pays servi ne s'appelle « " + GUYENNE + " »");
            var terres = guerre.Terres.Terres.Where(t => t.Pays == pays).ToArray();
            if (terres.Length == 0) throw Faux("échantillon vide : aucune terre servie n'est à « " + GUYENNE + " »");
            var accueil = cabinet.Accueil; for (var a = ScenarioAccueil.Designer(cabinet, guerre, GUYENNE); a.MoveNext();) yield return null;
            var cellules = carte.Lue.Cellules.Where(c => guerre.Terres.PaysDe(c.CellId) == pays).ToArray();
            if (cellules.Length == 0) throw Faux("échantillon vide : la carte ne dessine aucune terre de « " + GUYENNE + " »");
            Cadrer(carte, guerre, Boite(carte, cellules), MARGE_DU_PAYS);
            for (int i = 0; i < IMAGES_DE_POSE; i++) yield return null;
            var s = ScenarioAccueil.Stabiliser(cabinet); while (s.MoveNext()) yield return null;
            // Les habitants du pays d'abord.
            long n = guerre.Terres.HabitantsDu(pays) ?? throw Faux("les habitants de la Guyenne ne sont pas servis"); string fiche = accueil.TexteDeLaFiche, premiere = AccueilDuPays.DU_PAYS + " : " + TexteDuMonde.Nombre(n); string[] lignes = fiche.Split('\n');
            if (accueil.TexteDuNom != GUYENNE) throw Faux("le nom de l'accueil n'est pas « " + GUYENNE + " » : « " + accueil.TexteDuNom + " »");
            if (lignes[0] != premiere) throw Faux("la fiche ne commence pas par « " + premiere + " » : « " + EnUneLigne(fiche) + " »");
            // La maison avec ses vassaux ne s'écrit que si elle ne compte pas les mêmes habitants que le pays, déjà dits.
            string maison = accueil.Montree.Id; var tenues = System.Threading.Tasks.Task.Run(() => { using (var c = new ClientPays(carte.port, DELAI_DU_SERVICE)) return c.LireTerres(maison); });
            for (var a = AttentesDeCapture.Attendre(tenues, "les terres de la maison « " + maison + " »"); a.MoveNext();) yield return null;
            if (!tenues.Result.Presente) throw Faux("les terres de la maison « " + maison + " » ne sont pas servies : " + tenues.Result.Absence);
            long avec = tenues.Result.Donnees.Habitants; string[] dites = lignes.Where(l => l.StartsWith(AccueilDuPays.AVEC_LES_VASSAUX, StringComparison.Ordinal)).ToArray(), attendues = avec == n ? new string[0] : new[] { AccueilDuPays.AVEC_LES_VASSAUX + " : " + TexteDuMonde.Nombre(avec) };
            if (!dites.SequenceEqual(attendues)) throw Faux("la fiche dit « " + string.Join(" | ", dites) + " » de la maison qui compte " + avec + " habitants avec ses vassaux, pour un pays de " + n);
            Debug.Log("CAPTURE survol-et-depart : accueil de la Guyenne au tick " + cabinet.Partie.Monde.Donnees.Monde.Tick + ", " + cellules.Length + " terres cadrées : « " + accueil.TexteDuNom + " » « " + EnUneLigne(fiche) + " »");
            yield return carte.camera;
        }

        [ScenarioDeCapture(GROUPE, "5-choix-navarre", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator ChoixNavarre(Camera camera)
        {
            var (carte, cabinet, guerre) = ScenarioAccueil.Lire();
            Cacher(carte, cabinet);
            var horloge = carte.GetComponent<HorlogeDeCarte>() ?? throw Faux("pas d'horloge sur la carte");
            for (var a = AttentesDeCapture.Jusqua(() => horloge.Lue != null, () => "l'horloge n'est pas servie : " + horloge.Absence); a.MoveNext();) yield return null;
            // Le monde s'ouvre en pause : la promesse. Il n'est pas mis en pause ici ; s'il court, la promesse est rompue.
            if (!horloge.EnPause) throw Faux("le monde ne s'ouvre pas en pause : " + horloge.Lue.JoursParSeconde.ToString("R", CultureInfo.InvariantCulture) + " jours par seconde avant le choix");
            for (var a = ScenarioAccueil.Designer(cabinet, guerre, NAVARRE); a.MoveNext();) yield return null;
            // « Commencer » seul : le temps n'est jamais lancé. Un jour se joue, et le monde reste en pause.
            for (var c = ScenarioAccueil.Commencer(cabinet); c.MoveNext();) yield return c.Current;
            var ecran = cabinet.Ecran; for (var a = AttentesDeCapture.Jusqua(() => ecran.Bandeau.NomEcrit == NAVARRE && ecran.Temps.DateEcrite == TexteDuMonde.Date(horloge.Lue.Date),
                () => "le bandeau dit « " + ecran.Bandeau.NomEcrit + " » au « " + ecran.Temps.DateEcrite + " », le monde est au « " + TexteDuMonde.Date(horloge.Lue.Date) + " »"); a.MoveNext();) yield return null;
            var s = ScenarioAccueil.Stabiliser(cabinet); while (s.MoveNext()) yield return null;
            var lue = horloge.Lue; dateNotee = lue.Date; tickNote = lue.Tick; texteNote = ecran.Temps.DateEcrite;
            Debug.Log("CAPTURE survol-et-depart : la Navarre choisie, le temps en pause au tick " + tickNote + ", date servie jour " + lue.Date.JourDeLAnnee + " de " + lue.Date.Annee + ", date écrite « " + texteNote + " »");
            yield return carte.camera;
        }

        [ScenarioDeCapture(GROUPE, "6-choix-navarre-plus-tard", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator ChoixNavarrePlusTard(Camera camera)
        {
            var (carte, cabinet, _) = ScenarioAccueil.Lire();
            if (dateNotee == null) throw Faux("aucune date notée : « 5-choix-navarre » n'a pas réussi");
            var horloge = carte.GetComponent<HorlogeDeCarte>() ?? throw Faux("pas d'horloge sur la carte"); double depuis = Time.realtimeSinceStartupAsDouble;
            while (Time.realtimeSinceStartupAsDouble - depuis < PLUS_TARD_S) yield return null;
            var s = ScenarioAccueil.Stabiliser(cabinet); while (s.MoveNext()) yield return null;
            // Tant que rien ne change, la carte garde la même horloge : c'est au service de dire que le monde n'a pas bougé, et la carte doit dire comme lui.
            var servie = System.Threading.Tasks.Task.Run(() => { using (var c = new ClientHorloge(carte.port, DELAI_DU_SERVICE)) return c.Lire(); });
            for (var a = AttentesDeCapture.Attendre(servie, "l'horloge du service"); a.MoveNext();) yield return null;
            if (!servie.Result.Presente) throw Faux("l'horloge du service n'est pas servie : " + servie.Result.Absence); if (horloge.Absence != null) throw Faux("la carte ne lit plus l'horloge : " + horloge.Absence);
            var lue = servie.Result.Donnees; var date = lue.Date; if (horloge.Lue.Tick != lue.Tick) throw Faux("la carte est au tick " + horloge.Lue.Tick + ", le service au tick " + lue.Tick);
            if (lue.JoursParSeconde != 0 || !horloge.EnPause) throw Faux("l'horloge n'est plus en pause : " + lue.JoursParSeconde.ToString("R", CultureInfo.InvariantCulture) + " jours par seconde");
            if (date.Annee != dateNotee.Value.Annee || date.JourDeLAnnee != dateNotee.Value.JourDeLAnnee || lue.Tick != tickNote)
                throw Faux("le temps a avancé sans être lancé : jour " + dateNotee.Value.JourDeLAnnee + " de " + dateNotee.Value.Annee + " tick " + tickNote + " devient jour " + date.JourDeLAnnee + " de " + date.Annee + " tick " + lue.Tick);
            if (cabinet.Ecran.Temps.DateEcrite != texteNote) throw Faux("la date écrite a changé : « " + texteNote + " » devient « " + cabinet.Ecran.Temps.DateEcrite + " »");
            Debug.Log("CAPTURE survol-et-depart : plus tard (" + (Time.realtimeSinceStartupAsDouble - depuis).ToString("0.#", CultureInfo.InvariantCulture) + " s), toujours en pause au tick " + lue.Tick + ", jour " + date.JourDeLAnnee + " de " + date.Annee + ", date écrite « " + texteNote + " »");
            yield return carte.camera;
        }

        // Le survol d'une ville nommée : la vue la cadre au milieu de la partie libre, son point d'écran donne le lieu par `SolSous` puis `LieuSous`,
        // et l'infobulle de ce lieu, en mode automatique, dit d'abord son pays.
        static IEnumerator SurvolDuneVille(CarteDessinee carte, CabinetDeCarte cabinet, CarteDeLaGuerre guerre, string nom, string pays)
        {
            Cacher(carte, cabinet);
            Vector3 ici = default; CelluleDeCarte cellule = null;
            var v = AttendreLaVille(carte, nom, ville => { ici = ville.ici; cellule = ville.cellule; }); while (v.MoveNext()) yield return null;
            ScenarioAccueil.Viser(carte, guerre, new Vector2(ici.x, ici.z), DEMI_DU_SURVOL_KM);
            for (int i = 0; i < IMAGES_DE_POSE; i++) yield return null;
            Vector2 ecran = EcranDe(carte, new Vector2(ici.x, ici.z), nom);
            var sol = carte.SolSous(ecran) ?? throw Faux("aucun sol sous le point d'écran " + ecran + " de « " + nom + " »");
            var lieu = carte.LieuSous(sol) ?? throw Faux("aucun lieu sous le point d'écran " + ecran + " de « " + nom + " »");
            if (lieu.cellule.CellId != cellule.CellId) throw Faux("le point d'écran de « " + nom + " » tombe sur la terre " + lieu.cellule.CellId + ", pas sur la sienne (" + cellule.CellId + ")");
            var texte = new Texte();
            var s = MontrerLInfobulle(carte, cabinet, guerre, ecran, lieu.cellule, lieu.rang, nom, pays, texte); while (s.MoveNext()) yield return null;
            Debug.Log("CAPTURE survol-et-depart : " + nom + " (terre " + lieu.cellule.CellId + ", lieu " + lieu.rang + ", écran " + ecran + ") : « " + EnUneLigne(texte.Valeur) + " »");
        }

        // L'infobulle du lieu au point d'écran, lue puis fixée pendant STABLE_S ; elle commence par le pays attendu, sur sa propre ligne, jamais par une maison.
        static IEnumerator MontrerLInfobulle(CarteDessinee carte, CabinetDeCarte cabinet, CarteDeLaGuerre guerre, Vector2 ecran, CelluleDeCarte cellule, long rang, string quoi, string pays, Texte rendu)
        {
            var bulle = carte.GetComponent<InfobulleDeTerre>() ?? throw Faux("pas d'infobulle de terre sur la carte");
            bulle.automatique = true;
            void Pas() => bulle.Pas(ecran, cellule, Time.realtimeSinceStartupAsDouble, rang);
            bool Lu() { string t = bulle.TexteAffiche; return t != null && !t.Contains("en lecture") && !t.Contains(DossierTerritoire.ATTENTE) && !t.Contains("Lecture indisponible"); }
            Pas();
            for (var a = AttentesDeCapture.Jusqua(() => { Pas(); return Lu(); }, () => "infobulle de « " + quoi + " » non lue : « " + bulle.TexteAffiche + " »"); a.MoveNext();) yield return null;
            string avant = bulle.TexteAffiche; double depuis = Time.realtimeSinceStartupAsDouble, fin = depuis + 20;
            while (Time.realtimeSinceStartupAsDouble - depuis < STABLE_S && Time.realtimeSinceStartupAsDouble < fin)
            {
                yield return null; Pas();
                if (bulle.TexteAffiche != avant) { avant = bulle.TexteAffiche; depuis = Time.realtimeSinceStartupAsDouble; }
            }
            string texte = bulle.TexteAffiche;
            if (!Lu() || Time.realtimeSinceStartupAsDouble - depuis < STABLE_S) throw Faux("l'infobulle de « " + quoi + " » ne se fixe pas : « " + texte + " »");
            if (!texte.StartsWith(pays + "\n", StringComparison.Ordinal)) throw Faux("l'infobulle de « " + quoi + " » ne commence pas par « " + pays + " » seul sur sa ligne : « " + EnUneLigne(texte) + " »");
            rendu.Valeur = texte;
        }

        // Cache l'infobulle d'un scénario précédent : le feuillet et le texte noté.
        static void Cacher(CarteDessinee carte, CabinetDeCarte cabinet)
        {
            var bulle = carte.GetComponent<InfobulleDeTerre>();
            if (bulle != null) bulle.Pas(Vector2.zero, null, Time.realtimeSinceStartupAsDouble);
            Infobulle.Cacher(cabinet.Ecran.Toile);
        }

        // La ville de ce nom et sa terre, par la carte servie ; sinon par l'atlas (les capitales que la carte ne nomme pas), dont le pied se lit
        // dans la terre sous lui. Le point rendu est en km locaux, sur le sol. Nul : ni l'une ni l'autre ne la sert (encore).
        static (Vector3 ici, CelluleDeCarte cellule)? ChercherLaVille(CarteDessinee carte, string nom)
        {
            if (carte.Lue == null) return null;
            foreach (var cellule in carte.Lue.Cellules)
                foreach (var ville in cellule.Villes)
                    if (ville.Nom == nom && carte.PositionSurLaCarte(ville.Position, 0f) is Vector3 place) return (place, cellule);
            var villes = carte.GetComponent<VillesDeCarte>();
            if (villes != null)
                foreach (var capitale in villes.Capitales)
                    if (capitale.nom == nom && carte.CelluleSous(carte.transform.TransformPoint(capitale.pied)) is CelluleDeCarte terre) return (capitale.pied, terre);
            return null;
        }

        // La ville de ce nom, attendue le temps que l'atlas se lise ; absente de la carte comme de l'atlas, le scénario échoue.
        static IEnumerator AttendreLaVille(CarteDessinee carte, string nom, Action<(Vector3 ici, CelluleDeCarte cellule)> rendre)
        {
            for (var a = AttentesDeCapture.Jusqua(() => ChercherLaVille(carte, nom) != null, () => "ni la carte ni l'atlas ne servent la ville « " + nom + " »"); a.MoveNext();) yield return null;
            rendre(ChercherLaVille(carte, nom).Value);
        }

        // La boîte tenue dans la partie libre, élargie de `marge` de chaque côté (en part de sa taille) ; jamais plus près que la vue la plus proche.
        static void Cadrer(CarteDessinee carte, CarteDeLaGuerre guerre, (Vector2 min, Vector2 max) boite, float marge = 0.1f)
        {
            Vector2 taille = (boite.max - boite.min) * (1f + 2f * marge); Rect libre = carte.Vue.Libre;
            ScenarioAccueil.Viser(carte, guerre, (boite.min + boite.max) / 2f, Mathf.Max(VueDeCarte.DEMI_MIN_KM, taille.y / 2f / libre.height, taille.x / 2f / (carte.camera.aspect * libre.width)));
        }
        // Ce point de l'écran (en parts) est dans la partie libre, sans toucher ses bords.
        static bool Dedans(CarteDessinee carte, Vector3 v) { Rect l = carte.Vue.Libre; return v.z > 0f && v.x >= l.xMin + BORD && v.x <= l.xMax - BORD && v.y >= l.yMin + BORD && v.y <= l.yMax - BORD; }

        // La boîte des contours extérieurs de ces cellules, en km locaux de la carte (mètres servis moins l'origine, en km).
        static (Vector2 min, Vector2 max) Boite(CarteDessinee carte, IEnumerable<CelluleDeCarte> cellules)
        {
            PointCarte origine = carte.Origine ?? throw Faux("la carte posée n'a pas d'origine");
            Vector2 min = new Vector2(float.PositiveInfinity, float.PositiveInfinity), max = new Vector2(float.NegativeInfinity, float.NegativeInfinity);
            foreach (var cellule in cellules)
                foreach (var polygone in cellule.Contour)
                    foreach (PointCarte p in polygone.Exterieur)
                    {
                        var km = new Vector2((float)((p.X - origine.X) / 1000.0), (float)((p.Y - origine.Y) / 1000.0));
                        min = Vector2.Min(min, km); max = Vector2.Max(max, km);
                    }
            if (float.IsInfinity(min.x)) throw Faux("aucun contour servi à cadrer");
            return (min, max);
        }

        static Vector3 Monde(CarteDessinee carte, Vector2 km) => carte.transform.TransformPoint(new Vector3(km.x, 0f, km.y));

        // Le point d'écran d'un point du sol (km locaux), posé sur le relief ; il doit tenir dans la partie libre, sans toucher ses bords.
        static Vector2 EcranDe(CarteDessinee carte, Vector2 km, string quoi)
        {
            Vector3 v = carte.camera.WorldToViewportPoint(carte.transform.TransformPoint(carte.SurLeSol(km.x, km.y, 0f)));
            if (!Dedans(carte, v)) throw Faux("« " + quoi + " » n'est pas dans la partie libre : à l'image " + v + ", partie libre " + carte.Vue.Libre);
            return carte.camera.WorldToScreenPoint(carte.transform.TransformPoint(carte.SurLeSol(km.x, km.y, 0f)));
        }

        // Un point d'écran dont `LieuSous` rend ce lieu de cette terre : la boîte de la terre est balayée en grille, puis les points trouvés
        // sont essayés du plus central au plus excentré, chacun relu par l'écran (`SolSous`, `LieuSous`) comme le fait la souris.
        static Vector2? ChercherUnPoint(CarteDessinee carte, long cellId, long rang, (Vector2 min, Vector2 max) boite, out int candidats)
        {
            var trouves = new List<Vector2>(); Vector2 taille = boite.max - boite.min;
            for (int j = 0; j < GRILLE_DES_LIEUX; j++)
                for (int i = 0; i < GRILLE_DES_LIEUX; i++)
                {
                    var km = boite.min + new Vector2((i + .5f) / GRILLE_DES_LIEUX * taille.x, (j + .5f) / GRILLE_DES_LIEUX * taille.y);
                    var lieu = carte.LieuSous(Monde(carte, km));
                    if (lieu.HasValue && lieu.Value.cellule.CellId == cellId && lieu.Value.rang == rang) trouves.Add(km);
                }
            candidats = trouves.Count;
            if (trouves.Count == 0) return null;
            Vector2 centre = trouves.Aggregate(Vector2.zero, (s, k) => s + k) / trouves.Count;
            foreach (var km in trouves.OrderBy(k => (k - centre).sqrMagnitude))
            {
                Vector3 v = carte.camera.WorldToViewportPoint(carte.transform.TransformPoint(carte.SurLeSol(km.x, km.y, 0f)));
                if (!Dedans(carte, v)) continue;
                Vector2 ecran = carte.camera.WorldToScreenPoint(carte.transform.TransformPoint(carte.SurLeSol(km.x, km.y, 0f)));
                var sol = carte.SolSous(ecran); var relu = sol.HasValue ? carte.LieuSous(sol.Value) : null;
                if (relu.HasValue && relu.Value.cellule.CellId == cellId && relu.Value.rang == rang) return ecran;
            }
            return null;
        }

        static string EnUneLigne(string texte) => texte == null ? "(aucun texte)" : texte.Replace("\n", " | ");

        static InvalidOperationException Faux(string raison) => new InvalidOperationException("survol et départ : " + raison);
    }
}
