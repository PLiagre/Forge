using System.Collections.Generic;
using System.Linq;
using Forge.Interface;
using Forge.Pont;
using UnityEngine;
using UnityEngine.UI;

namespace Forge.Montagne
{
    // Ce que l'écran pose sur la ville elle-même : une étiquette à chaque point d'eau quand on regarde l'eau, et le sceau du passant qu'on suit. Une étiquette se lit toujours en entier : aucun
    // panneau ne la couvre, et elle n'en couvre pas une autre.
    public sealed class ReperesDeLaVille
    {
        const float AU_DESSUS = 5, SCEAU = 26, BORD = 8; // de combien de mètres le pied d'une étiquette passe le sol ; les points de la toile

        readonly CiteDeMontagne cite; readonly Camera oeil; readonly RectTransform toile, racine; readonly Image sceau; readonly List<(EtiquetteDeLieu plaque, Vector3 ou)> etiquettes = new List<(EtiquetteDeLieu, Vector3)>(); readonly Vector3[] coins = new Vector3[4]; string ecrites;
        // Ce que disent les étiquettes que l'écran montre.
        public IEnumerable<string> Etiquettes => etiquettes.Where(e => racine.gameObject.activeSelf && e.plaque.Visible).Select(e => e.plaque.Mots);

        public ReperesDeLaVille(RectTransform toile, CiteDeMontagne cite, Camera oeil)
        {
            this.toile = toile; this.cite = cite; this.oeil = oeil; racine = Pieces.Couvrir(toile, "Points d'eau"); racine.gameObject.SetActive(false); sceau = SocleInterface.Sceau(toile, 0, 0); sceau.name = "Celui qu'on suit"; sceau.gameObject.SetActive(false);
            var r = sceau.rectTransform; r.anchorMin = r.anchorMax = new Vector2(.5f, .5f); r.pivot = new Vector2(.5f, 0); r.sizeDelta = new Vector2(SCEAU, SCEAU); r.SetAsFirstSibling(); racine.SetAsFirstSibling(); // sous les panneaux
        }

        // Une étiquette par point d'eau : son nom, le mot de son eau, ceux qui y boivent. Elles ne se refont que si l'une change.
        public void Etiqueter(IReadOnlyList<PointDEau> points)
        {
            string Dire(PointDEau p) => p.Mot + ", " + MotsDuLivre.Compter(p.Habitants, "habitant", "habitants"); string voulu = string.Join("\n", points.Select(p => p.Nom + Dire(p))); if (voulu == ecrites) return;
            ecrites = voulu; foreach (var e in etiquettes) e.plaque.Oter(); etiquettes.Clear();
            foreach (var p in points) { var ou = cite.PointDEau(p.Nom, p.Lot); etiquettes.Add((new EtiquetteDeLieu(racine, SignesDeLaVille.EAU, p.Nom, Dire(p), SocleInterface.TeintesDuPlan[p.Classe]), new Vector3(ou.x, cite.Sol(ou.x, ou.y) + AU_DESSUS, ou.y))); }
        }

        // À chaque image, une fois la caméra et les rues posées. `suivi` : celui qu'on suit, et où il est.
        public void Afficher(bool eau, IEnumerable<RectTransform> panneaux, (Personne p, Vector3 pieds)? suivi)
        {
            Sceller(suivi); if (racine.gameObject.activeSelf != eau) racine.gameObject.SetActive(eau); if (!eau) return; var ecran = new Rect(-toile.rect.width / 2 + BORD, -toile.rect.height / 2 + BORD, toile.rect.width - 2 * BORD, toile.rect.height - 2 * BORD); var pris = panneaux.Select(Place).ToList();
            foreach (var (plaque, q) in etiquettes.Select(e => (e.plaque, q: oeil.WorldToViewportPoint(e.ou))).OrderBy(x => x.q.y))
            {
                plaque.Visible = q.z > 0 && q.x > 0 && q.x < 1 && q.y > 0 && q.y < 1; if (!plaque.Visible) continue; var pied = Ici(q); var r = PlaceDesEtiquettes.Trouver(pied, plaque.Taille, ecran, pris); pris.Add(r); plaque.Placer(pied, r);
            }
        }

        void Sceller((Personne p, Vector3 pieds)? suivi)
        {
            bool la = false; if (suivi is (Personne p, Vector3 pieds)) { var q = oeil.WorldToViewportPoint(pieds + Vector3.up * (cite.Rues.Taille(p) + .12f)); la = q.z > 0; sceau.rectTransform.anchoredPosition = Ici(q); } if (sceau.gameObject.activeSelf != la) sceau.gameObject.SetActive(la);
        }
        // Un point de la vue, depuis le milieu de la toile ; et la place d'un panneau, de même.
        Vector2 Ici(Vector3 q) => new Vector2((q.x - .5f) * toile.rect.width, (q.y - .5f) * toile.rect.height);
        Rect Place(RectTransform r) { r.GetWorldCorners(coins); Vector2 bas = toile.InverseTransformPoint(coins[0]), haut = toile.InverseTransformPoint(coins[2]); return new Rect(bas, haut - bas); }
    }
}
