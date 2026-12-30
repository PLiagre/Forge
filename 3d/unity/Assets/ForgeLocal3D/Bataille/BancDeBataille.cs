using System;
using System.Collections;
using System.Collections.Generic;
using System.Threading.Tasks;
using Forge.Montagne;
using Forge.Pont;
using Unity.Mathematics;
using UnityEngine;

namespace Forge.Bataille
{
    // Le banc de la bataille : lancée avec `-forgeBataille` et `-forgeMesureMontagne`, elle va à ses capitaines, le monde la joue jusqu'à ce que les lignes se tiennent, puis elle continue sous
    // les vues d'essai. Ce qui se mesure est la partie telle qu'elle se joue : le monde calcule derrière, l'écran est dessus, et le film court à l'allure ordinaire.
    [RequireComponent(typeof(ChampDeBataille))]
    public sealed class BancDeBataille : MonoBehaviour, IVuesDEssai
    {
        const float AU_CONTACT = 0.25f; const int PAS = 8; static readonly TimeSpan DELAI = TimeSpan.FromSeconds(60); // la part des hommes dont la troupe est au corps à corps quand la mesure commence ; les pas demandés à la fois
        ChampDeBataille champ; List<VueDEssai> vues;

        public IReadOnlyList<VueDEssai> Vues() => vues;
        public bool AvecSonEcran => true;
        public string Compte() { int debout = 0; for (int i = 0; i < champ.Bataille.Troupes.Length; i++) debout += champ.Armees.Hommes.Debout(i); return " ; hommes debout " + debout + ", dessinés " + champ.Armees.Foule.Vus + " (" + string.Join(" + ", champ.Armees.Foule.VusParNiveau) + ")"; }

        IEnumerator Start()
        {
            champ = GetComponent<ChampDeBataille>(); while (champ.Main == null) { if (champ.Absence != null) throw new InvalidOperationException("banc de la bataille : " + champ.Absence); yield return null; } champ.Main.automatique = true; if (champ.Menee) champ.Confier(); while (champ.Menee || champ.Confiante) yield return null;
            var film = champ.Armees.Film; long id = champ.Bataille.Identifiant; using (var client = new ClientBataille(champ.Port, DELAI)) while (AuContact(film) < AU_CONTACT)
            {
                if (film.Issue != null) throw new InvalidOperationException("banc de la bataille : elle a fini sans que les lignes se tiennent"); var vol = Task.Run(() => client.Avancer(id, PAS)); while (!vol.IsCompleted) yield return null; if (!vol.Result.Presente) throw new InvalidOperationException("banc de la bataille : " + vol.Result.Absence); champ.Meneur.Recevoir(vol.Result.Donnees);
            }
            champ.Armees.AllerA(film.Fin - film.PasS); champ.Meneur.Vitesse = Meneur.ORDINAIRE; champ.Meneur.Reprendre(); yield return null; champ.Oeil.enabled = false; vues = Regards();
        }

        float AuContact(Film film) { float n = 0, tous = 0; foreach (var e in film.Pas(film.Dernier).Troupes) { tous += e.Hommes; if (e.Attitude == Attitude.Melee) n += e.Hommes; } return n / math.max(1, tous); }

        // De haut, à mi-hauteur, au ras des rangs, derrière les siens, et une course au-dessus de la ligne.
        List<VueDEssai> Regards()
        {
            float2 milieu = 0; float n = 0; int large = -1; var scene = champ.Armees.Scene; for (int i = 0; i < scene.Vues.Count; i++) { var v = scene.Vues[i]; if (v.attitude != Attitude.Melee) continue; milieu += v.centre * v.hommes; n += v.hommes; if (champ.Bataille.Troupes[i].Camp == math.max(0, champ.Camp) && (large < 0 || v.front > scene.Vues[large].front)) large = i; }
            milieu /= math.max(1, n); var t = scene.Vues[large < 0 ? 0 : large]; float2 vers = t.face, cote = Rangs.Droite(vers); VueDEssai V(string nom, float2 de, float haut, float2 a, float dessus) => new VueDEssai(nom, champ.Terrain.Saison, new Vector3(de.x, champ.Terrain.Hauteur(de.x, de.y) + haut, de.y), new Vector3(a.x, champ.Terrain.Hauteur(a.x, a.y) + dessus, a.y), 45);
            float2 devant = t.centre + vers * (t.profondeur / 2); var course = V("5-course", milieu - cote * 90 - vers * 26, 13, milieu - vers * 6, 0); course.trajet = new Vector3(cote.x, 0, cote.y) * 150;
            return new List<VueDEssai> { V("1-haut", milieu - vers * 210, 120, milieu + vers * 20, 0), V("2-mi-hauteur", milieu - vers * 55, 24, milieu + vers * 14, 0), V("3-rangs", devant + cote * (t.front / 2 + 6) + vers * 2.5f, 2, t.centre - cote * t.front * 0.3f, 1.2f), V("4-derriere", milieu - vers * 34 + cote * 6, 6, milieu + vers * 30, 1), course };
        }
    }
}
