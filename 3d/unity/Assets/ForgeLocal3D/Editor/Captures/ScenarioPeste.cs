using System.Collections;
using System.Linq;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;
using static ForgeLocal3D.Captures.ScenarioInterface;

namespace ForgeLocal3D.Captures
{
    // La peste en Savoie, branchée au vrai service et menée à la souris, en 1920 × 1080, sans l'IA : 1 son fanion dans la rangée des alertes, et ce qu'il dit ;
    // 2 un clic dessus : la carte y est, sa province ouverte, avec le geste qui la ferme ou qui la rouvre. Elle se cherche jour après jour à partir de JOUR.
    static class ScenarioPeste
    {
        const string GROUPE = "peste", SORTE = "peste"; const int LARGEUR = ScenarioAccueil.LARGEUR, HAUTEUR = ScenarioAccueil.HAUTEUR, JOUR = 1285, RECHERCHE = 60;

        [ScenarioDeCapture(GROUPE, "1-fanion", Largeur = LARGEUR, Hauteur = HAUTEUR, Ticks = JOUR)]
        static IEnumerator Fanion(Camera camera)
        {
            for (var o = ScenarioAccueil.OuvrirLaCarte(); o.MoveNext();) yield return o.Current; var (_, cabinet, guerre) = ScenarioAccueil.Lire();
            for (var d = ScenarioAccueil.Designer(cabinet, guerre, "Savoie"); d.MoveNext();) yield return d.Current; for (var c = ScenarioAccueil.Commencer(cabinet); c.MoveNext();) yield return c.Current;
            for (int jour = 0; Alerte(cabinet) == null; jour++) { if (jour > RECHERCHE) throw Faux("la peste n'est pas venue en Savoie du jour " + JOUR + " au jour " + (JOUR + RECHERCHE)); for (var p = Passer(1); p.MoveNext();) yield return p.Current; }
            ScenarioAccueil.MontrerLInfobulle(cabinet, Cadre(cabinet)); for (var f = Finir("le fanion de la peste"); f.MoveNext();) yield return f.Current;
        }

        [ScenarioDeCapture(GROUPE, "2-province", Largeur = LARGEUR, Hauteur = HAUTEUR)]
        static IEnumerator Province(Camera camera)
        {
            var (carte, cabinet, _) = ScenarioAccueil.Lire(); Infobulle.Cacher(cabinet.Ecran.Toile); long cellule = Alerte(cabinet).Cas[0].CellId.Value; GestesDeCapture.CliquerAuPointeur(carte.camera, Cadre(cabinet)); var lecture = cabinet.LectureDeLaProvince;
            for (var a = AttentesDeCapture.Jusqua(() => cabinet.Volet.Montree == cabinet.Province.Page && lecture.Montree?.CellId == cellule && lecture.Montree.Peste != null, () => "la peste ne mène pas à la terre " + cellule + " : " + lecture.Absence); a.MoveNext();) yield return null;
            for (var f = Finir("la province que la peste menace"); f.MoveNext();) yield return f.Current;
        }

        static AlerteLue Alerte(CabinetDeCarte cabinet) => cabinet.Ecran.Alertes.Montrees.FirstOrDefault(a => a.Sorte == SORTE);
        static RectTransform Cadre(CabinetDeCarte cabinet) => (RectTransform)cabinet.Ecran.Alertes.Cadre.Find(Alerte(cabinet).Nom) ?? throw Faux("la peste n'a pas de fanion");
    }
}
