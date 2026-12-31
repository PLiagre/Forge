using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using Forge.Bataille;
using Forge.Interface;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.InputSystem.LowLevel;
using static ForgeLocal3D.Captures.EpreuveDeBataille;

namespace ForgeLocal3D.Captures
{
    // Une bataille du joueur menée à la souris, de la carte à la carte, contre le vrai service, qui doit porter son drapeau d'épreuve (`-forgeServiceEpreuve`) : lui seul met deux armées face à face.
    //   1-rencontre  sur la carte, le temps lancé par le joueur s'arrête devant deux armées ; la fenêtre s'ouvre d'elle-même et dit leurs forces ;
    //   2-champ     « Mener la bataille » ouvre le champ que le monde sert, les armées y sont rangées, avant le combat ; joué sans le précédent, il s'ouvre comme `--bataille` ;
    //   3-ordres    un rectangle prend l'aile gauche, un trait tiré à droite la range : le monde a inscrit ces ordres, et personne d'autre n'en a reçu ; la molette tournée sur l'étiquette d'une troupe ennemie en approche ;
    //   4-melee     les lignes se joignent, vues à mi-hauteur ;
    //   5-rangs     la même mêlée au ras des hommes ;
    //   6-fin       le capitaine reprend la main et finit ; les pertes écrites sont celles du monde ;
    //   7-carte     « Revenir à la carte » ramène au lieu du combat : la fenêtre dit les mêmes pertes, et l'armée du pays n'a plus que ceux qui restent.
    // Chaque scénario compare ce qu'il photographie à une lecture neuve de `/bataille`, et échoue sinon.
    static class ScenarioBataille
    {
        const int HOMMES = 1500, ADVERSAIRES = 1400;

        [ScenarioDeCapture("bataille", "1-rencontre", Largeur = LARGE, Hauteur = HAUT, Ticks = PREMIER_JOUR)]
        static IEnumerator Rencontre(Camera camera)
        {
            for (var e = PrendreLaSavoie(); e.MoveNext();) yield return null; long cellule = Demander(() => { using (var c = new ClientBataille(Port, DELAI)) return c.MonterUneBataille(HOMMES, ADVERSAIRES); }).CellId; EngagementLu b = null; for (var e = Rencontrer(x => b = x); e.MoveNext();) yield return null;
            if (b.CellId != cellule || b.Assaut != null) throw Faux("la bataille est en " + b.CellId + ", attendue en " + cellule + " et en rase campagne"); var (carte, cabinet, _) = ScenarioAccueil.Lire(); Offre(cabinet, FenetreDeBataille.MENER, FenetreDeBataille.CONFIER, FenetreDeBataille.SE_DEROBER); yield return carte.camera;
        }

        [ScenarioDeCapture("bataille", "2-champ", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Champ(Camera camera)
        {
            for (var e = Mener(new EssaiDeBataille { Hommes = HOMMES, Adversaires = ADVERSAIRES }); e.MoveNext();) yield return null; for (var e = Poser(1.5f); e.MoveNext();) yield return null; yield return vitre;
        }

        [ScenarioDeCapture("bataille", "3-ordres", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Ordres(Camera camera)
        {
            // L'aile gauche : les siennes qui sont à gauche du milieu, sur l'écran.
            champ.SePlacer(true); yield return null; yield return null; var siennes = Enumerable.Range(0, champ.Bataille.Troupes.Length).Where(champ.Main.ALui).ToList(); var points = siennes.SelectMany(Hommes).Where(p => p.x < LARGE * 0.42f).ToList(); if (points.Count < 20) throw Faux("l'aile gauche n'est pas à l'écran");
            var coin = new Vector2(points.Min(p => p.x) - 8, points.Min(p => p.y) - 8); var autre = new Vector2(LARGE * 0.42f, points.Max(p => p.y) + 8); for (var e = Tirer(() => Vers(coin), () => Vers(autre), MouseButton.Left); e.MoveNext();) yield return null;
            var prises = champ.Main.Choisies.ToList(); if (prises.Count < 2 || prises.Count >= siennes.Count) throw Faux("le rectangle a pris " + prises.Count + " troupes sur " + siennes.Count);
            // Un trait à soixante mètres devant elles.
            float2 milieu = 0, face = 0; foreach (int i in prises) { var v = champ.Armees.Scene.Vues[i]; milieu += v.centre; face += v.face; } milieu /= prises.Count; face = math.normalize(face); float2 droite = Rangs.Droite(face), a = milieu + face * 60 - droite * 75, z = milieu + face * 60 + droite * 75; int avant = Lue().Ordres.Count;
            for (var e = Tirer(() => Sol(a), () => Sol(z), MouseButton.Right); e.MoveNext();) yield return null;
            BatailleLue b = null; for (var e = AttentesDeCapture.Jusqua(() => { b = Lue(); return b.Ordres.Count > avant; }, () => "le monde n'a reçu aucun ordre"); e.MoveNext();) yield return null; var neufs = b.Ordres.Skip(avant).ToList();
            if (neufs.Any(o => !o.DuJoueur || o.Ordre != OrdreDeTroupe.AVANCER) || !neufs.Select(o => o.Troupe).OrderBy(i => i).SequenceEqual(prises)) throw Faux("le monde a inscrit " + string.Join(", ", neufs.Select(o => o.Troupe + " " + o.Ordre)) + " pour les troupes " + string.Join(", ", prises));
            foreach (var o in neufs) if (math.dot((float2)o.Vers.Value - milieu, face) < 20) throw Faux("la troupe " + o.Troupe + " n'est pas envoyée devant");
            for (var e = RoulerSurUnFanion(); e.MoveNext();) yield return null; champ.SePlacer(true);
            for (var e = Poser(0.6f); e.MoveNext();) yield return null; yield return vitre;
        }

        [ScenarioDeCapture("bataille", "4-melee", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Melee(Camera camera)
        {
            for (var e = Presser(PosteDeLaBataille.ENGAGER); e.MoveNext();) yield return null; if (champ.Meneur.EnPause) throw Faux("« " + PosteDeLaBataille.ENGAGER + " » ne lance pas le combat");
            // Le reste de l'armée charge ce qu'elle a devant elle : la main la prend tout entière et vise l'ennemi du milieu.
            champ.Main.ToutPrendre(); var ennemi = Enumerable.Range(0, champ.Bataille.Troupes.Length).Where(i => !champ.Main.ALui(i) && champ.Bataille.Troupes[i].Arme == ArmeDeTroupe.Pietons).OrderBy(i => math.abs(champ.Armees.Scene.Vues[i].centre.x)).First(); for (var e = Cliquer(() => Sol(champ.Armees.Scene.Vues[ennemi].centre), MouseButton.Right); e.MoveNext();) yield return null;
            for (var e = Presto(() => Enumerable.Range(0, champ.Bataille.Troupes.Length).Count(i => champ.Armees.Scene.Vues[i].attitude == Attitude.Melee && champ.Bataille.Troupes[i].Arme == ArmeDeTroupe.Pietons) >= 4, "les lignes ne se joignent pas"); e.MoveNext();) yield return null;
            for (var e = Jouer(12); e.MoveNext();) yield return null; Regarder(38, 0); champ.Main.Lacher(); for (var e = Poser(1); e.MoveNext();) yield return null; yield return vitre;
        }

        [ScenarioDeCapture("bataille", "5-rangs", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Rangs_(Camera camera) { Regarder(9, 62); for (var e = Poser(1.5f); e.MoveNext();) yield return null; yield return vitre; }

        [ScenarioDeCapture("bataille", "6-fin", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Fin(Camera camera) { for (var e = Confier(); e.MoveNext();) yield return null; for (var e = Finir(_ => { }); e.MoveNext();) yield return null; for (var e = Poser(1); e.MoveNext();) yield return null; yield return vitre; }

        [ScenarioDeCapture("bataille", "7-carte", Largeur = LARGE, Hauteur = HAUT)]
        static IEnumerator Retour(Camera camera)
        {
            int mien = champ.Camp; EngagementLu b = null; for (var e = RevenirALaCarte(x => b = x); e.MoveNext();) yield return null;
            var armees = Demander(() => { using (var c = new ClientGuerre(Port, DELAI)) return c.LireGuerres(); }).Armees.Where(a => b.Camps[mien].Armees.Contains(a.Identifiant)).ToList(); long restent = armees.Sum(a => a.Hommes); if (restent != b.Camps[mien].Bilan.Restent) throw Faux("l'armée du pays compte " + restent + " hommes, le bilan en laisse " + b.Camps[mien].Bilan.Restent);
            Debug.Log("CAPTURE bataille : de retour sur la carte, " + restent + " hommes restent de " + b.Camps[mien].Hommes); yield return ScenarioAccueil.Lire().Item1.camera;
        }

        // ---------- La souris ----------

        // La molette, quatre crans, sur l'étiquette d'une troupe ennemie que rien ne couvre : la caméra vise bien plus près d'elle.
        static IEnumerator RoulerSurUnFanion()
        {
            Vector2 Fanion(int i) => Milieu(poste.Toile.GetComponentsInChildren<RectTransform>().Single(r => r.name == "Fanion " + champ.Bataille.Troupes[i].Identifiant));
            float Loin(int i) => math.distance(champ.Oeil.Vise, champ.Armees.Scene.Vues[i].centre); var montres = new HashSet<string>(poste.Toile.GetComponentsInChildren<RectTransform>().Select(r => r.name));
            foreach (int i in Enumerable.Range(0, champ.Bataille.Troupes.Length).Where(i => !champ.Main.ALui(i) && montres.Contains("Fanion " + champ.Bataille.Troupes[i].Identifiant)))
            {
                // La main reste où était l'étiquette au premier cran, qui glisse dessous.
                for (int k = 0; k < 4; k++) { Etat(Fanion(i), false); yield return null; } if (champ.Main.Designee != i) continue; float avant = Loin(i);
                for (var e = Rouler(Fanion(i), 7); e.MoveNext();) yield return null; if (avant < 60 || Loin(i) > avant * 0.35f) throw Faux("la molette sur l'étiquette de la troupe " + i + " mène de " + avant + " m à " + Loin(i) + " m d'elle"); yield break;
            }
            throw Faux("aucune étiquette ennemie ne se laisse montrer");
        }
    }
}
