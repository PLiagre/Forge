using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using Forge.Montagne;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Bataille
{
    // Le banc de la bataille : lancée avec `-forgeBataille` ou `-forgeSiege`, et `-forgeMesureMontagne`, elle va à ses capitaines, le monde la joue jusqu'au fort de la mêlée, puis elle continue sous
    // les vues d'essai. Ce qui se mesure est la partie telle qu'elle se joue : le monde calcule derrière, l'écran est dessus, et le film court à l'allure ordinaire.
    [RequireComponent(typeof(ChampDeBataille))]
    public sealed class BancDeBataille : MonoBehaviour, IVuesDEssai
    {
        // La part des hommes dont la troupe est au corps à corps quand la mesure commence : sur un champ, les lignes se tiennent ; devant une ville, on se bat à la brèche, aux échelles et derrière les murs à la fois.
        const float SUR_LE_CHAMP = 0.25f, DEVANT_LA_VILLE = 0.5f; const int PAS = 8; static readonly TimeSpan DELAI = TimeSpan.FromSeconds(60); // les pas demandés à la fois, et ce qu'on les attend
        ChampDeBataille champ; List<VueDEssai> vues;

        public IReadOnlyList<VueDEssai> Vues() => vues;
        public bool AvecSonEcran => true;
        public string Compte() { int debout = 0; for (int i = 0; i < champ.Bataille.Troupes.Length; i++) debout += champ.Armees.Hommes.Debout(i); return " ; hommes debout " + debout + ", dessinés " + champ.Armees.Foule.Vus + " (" + string.Join(" + ", champ.Armees.Foule.VusParNiveau) + ")"; }

        IEnumerator Start()
        {
            champ = GetComponent<ChampDeBataille>(); while (champ.Main == null) { if (champ.Absence != null) throw new InvalidOperationException("banc de la bataille : " + champ.Absence); yield return null; } champ.Main.automatique = true; if (champ.Menee) champ.Confier(); while (champ.Menee || champ.Confiante) yield return null;
            var film = champ.Armees.Film; long id = champ.Bataille.Identifiant; using (var client = new ClientBataille(champ.Port, DELAI)) while (AuContact(film) < (champ.Terrain.Place == null ? SUR_LE_CHAMP : DEVANT_LA_VILLE))
            {
                if (film.Issue != null) throw new InvalidOperationException("banc de la bataille : elle a fini sans être allée jusque-là"); var vol = Task.Run(() => client.Avancer(id, PAS)); while (!vol.IsCompleted) yield return null; if (!vol.Result.Presente) throw new InvalidOperationException("banc de la bataille : " + vol.Result.Absence); champ.Meneur.Recevoir(vol.Result.Donnees);
            }
            champ.Armees.AllerA(film.Fin - film.PasS); champ.Meneur.Vitesse = Meneur.ORDINAIRE; champ.Meneur.Reprendre(); yield return null; champ.Oeil.enabled = false; vues = Regards();
        }

        float AuContact(Film film) { float n = 0, tous = 0; foreach (var e in film.Pas(film.Dernier).Troupes) { tous += e.Hommes; if (e.Attitude == Attitude.Melee) n += e.Hommes; } return n / math.max(1, tous); }

        VueDEssai Regard(string nom, float2 de, float haut, float2 a, float dessus) => new VueDEssai(nom, champ.Terrain.Saison, new Vector3(de.x, champ.Terrain.Hauteur(de.x, de.y) + haut, de.y), new Vector3(a.x, champ.Terrain.Hauteur(a.x, a.y) + dessus, a.y), 45);
        List<VueDEssai> Regards() => champ.Terrain.Place == null ? DuChamp() : DuMur();

        // Devant une ville, autour du mur que les machines ont battu, où l'on se presse : de haut avec la ville entière, de devant, au milieu de ceux qui attendent leur tour, du haut du mur sur ce qui se passe derrière, et une course au-dehors.
        List<VueDEssai> DuMur()
        {
            const int DEDANS = -1; var pire = champ.Armees.Film.Pas(0).Place.Degats.Where(d => d.EstUnPan && champ.Terrain.Pan(d.Rang) != null).OrderBy(d => d.Reste).ToArray(); if (pire.Length == 0) throw new InvalidOperationException("banc de la bataille : aucun mur n'est battu"); var mur = champ.Terrain.Pan(pire[0].Rang);
            VueDEssai V(string nom, float decale, float devant, float haut, float vers, float dessus) { float2 de = mur.Ou(mur.Longueur / 2 + decale, -devant); haut = math.max(haut, champ.Terrain.Faite(de.x, de.y) - champ.Terrain.Hauteur(de.x, de.y) + 2); return Regard(nom, de, haut, mur.Ou(mur.Longueur / 2, -vers), dessus); }
            var course = V("5-course", -90, 26, 13, 6, 0); course.trajet = new Vector3(mur.Sens.x, 0, mur.Sens.y) * 150; return new List<VueDEssai> { V("1-haut", 0, 210, 120, DEDANS * 40, 0), V("2-devant", 14, 58, 20, 0, 2), V("3-rangs", 10, 22, 2, 0, 2), V("4-du-mur", -24, DEDANS, 0, DEDANS * 14, 0), course };
        }

        // De haut, à mi-hauteur, au ras des rangs, derrière les siens, et une course au-dessus de la ligne.
        List<VueDEssai> DuChamp()
        {
            float2 milieu = 0; float n = 0; int large = -1; var scene = champ.Armees.Scene; for (int i = 0; i < scene.Vues.Count; i++) { var v = scene.Vues[i]; if (v.attitude != Attitude.Melee) continue; milieu += v.centre * v.hommes; n += v.hommes; if (champ.Bataille.Troupes[i].Camp == math.max(0, champ.Camp) && (large < 0 || v.front > scene.Vues[large].front)) large = i; }
            milieu /= math.max(1, n); var t = scene.Vues[large < 0 ? 0 : large]; float2 vers = t.face, cote = Rangs.Droite(vers);
            float2 devant = t.centre + vers * (t.profondeur / 2); var course = Regard("5-course", milieu - cote * 90 - vers * 26, 13, milieu - vers * 6, 0); course.trajet = new Vector3(cote.x, 0, cote.y) * 150;
            return new List<VueDEssai> { Regard("1-haut", milieu - vers * 210, 120, milieu + vers * 20, 0), Regard("2-mi-hauteur", milieu - vers * 55, 24, milieu + vers * 14, 0), Regard("3-rangs", devant + cote * (t.front / 2 + 6) + vers * 2.5f, 2, t.centre - cote * t.front * 0.3f, 1.2f), Regard("4-derriere", milieu - vers * 34 + cote * 6, 6, milieu + vers * 30, 1), course };
        }
    }
}
