using System;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.InputSystem;

namespace Forge.Montagne
{
    // On marche dans la rue, l'œil à 1,68 m : ZQSD, WASD ou les flèches ; Maj presse le pas ; la souris regarde, bouton droit
    // tenu. Page haut et Page bas lèvent la vue jusqu'aux toits. Il suit le sol et bute contre les maisons ; une charrette qui vient l'écarte.
    [RequireComponent(typeof(Camera))]
    public sealed class PromeneurDeMontagne : MonoBehaviour
    {
        public const float OEIL = 1.68f, PAS = 1.7f; public const int MOMENTS = 5; // où sont ses yeux ; ce qu'il marche en une seconde ; combien de moments d'avance il voit venir une charrette, celui-ci compris
        public VilleDeMontagne ville;
        public bool automatique; // piloté par une capture : ni clavier ni souris
        Vector2 ou = new Vector2(0.6f, -17); float cap, tangage = -2, leve;

        public void Placer(Vector3 oeil, Vector3 vers)
        {
            transform.position = oeil; transform.rotation = Quaternion.LookRotation(vers - oeil, Vector3.up);
            ou = new Vector2(oeil.x, oeil.z); cap = transform.eulerAngles.y; tangage = Mathf.DeltaAngle(0, transform.eulerAngles.x);
            leve = ville != null && ville.Sol != null && ville.Sol.Largeur > 0 ? oeil.y - ville.Sol.Hauteur(oeil.x, oeil.z) - OEIL : 0;
        }

        void Update()
        {
            if (automatique || ville == null || ville.Sol == null || ville.Sol.Largeur <= 0) return;
            var k = Keyboard.current; var m = Mouse.current; var pas = Vector2.zero;
            if (k != null)
            {
                if (k.upArrowKey.isPressed || k.wKey.isPressed || k.zKey.isPressed) pas.y++;
                if (k.downArrowKey.isPressed || k.sKey.isPressed) pas.y--;
                if (k.rightArrowKey.isPressed || k.dKey.isPressed) pas.x++;
                if (k.leftArrowKey.isPressed || k.aKey.isPressed || k.qKey.isPressed) pas.x--;
                if (k.pageUpKey.isPressed) leve += 6 * Time.unscaledDeltaTime;
                if (k.pageDownKey.isPressed) leve -= 6 * Time.unscaledDeltaTime;
                leve = Mathf.Clamp(leve, 0, 60);
            }
            if (m != null && m.rightButton.isPressed) { var d = m.delta.ReadValue(); cap += d.x * 0.12f; tangage = Mathf.Clamp(tangage - d.y * 0.12f, -80, 80); }
            float vitesse = (k != null && k.leftShiftKey.isPressed ? 4.6f : PAS) * (1 + leve * 0.4f);
            var avance = Quaternion.Euler(0, cap, 0) * new Vector3(pas.x, 0, pas.y).normalized * (vitesse * Time.unscaledDeltaTime);
            var x = ou + new Vector2(avance.x, 0); if (leve > 1 || !Bute(x)) ou = x;
            var z = ou + new Vector2(0, avance.z); if (leve > 1 || !Bute(z)) ou = z;
            if (leve <= 1) foreach (var places in ville.Roulants) ou = Ecarter(places, ou, PAS * Time.unscaledDeltaTime, Bute);
            transform.position = new Vector3(ou.x, ville.Sol.Hauteur(ou.x, ou.y) + OEIL + leve, ou.y);
            transform.rotation = Quaternion.Euler(tangage, cap, 0);
        }

        // Contre un bâtiment, à une demi-épaule près ; d'un bâtiment qu'on traverse, une porte de ville ou une halle, seuls ses pleins arrêtent.
        bool Bute(Vector2 p)
        {
            foreach (var b in ville.Batiments)
            {
                var l = b.objet.transform.InverseTransformPoint(new Vector3(p.x, b.objet.transform.position.y, p.y)); if (b.maison.pleins == null) { if (Dans(b.maison.emprise, l)) return true; } else foreach (var plein in b.maison.pleins) if (Dans(plein, l)) return true;
            }
            return false;
        }
        // Ce qu'une charrette fait faire à qui est à pied ; elle ne s'arrête pas pour lui. `places` : celle qu'elle tient à cette image, puis celles des moments
        // qui viennent. Quand elle va passer sur lui, il fait un pas de côté vers le bord le plus proche où rien ne le retient ; sans place à côté, il recule
        // devant elle jusqu'à en trouver. Contre son flanc, ou contre elle à l'arrêt, il reste dehors ; pris entre elle et un mur, il se laisse frôler plutôt
        // que de sauter ailleurs. `pas` : ce qu'il marche en une image.
        public static Vector2 Ecarter(Emprise[] places, Vector2 p, float pas, Func<Vector2, bool> bute)
        {
            const float EPAULE = 0.35f, FROLE = 0.3f; bool roule = math.distance(places[0].origine, places[places.Length - 1].origine) > 0.05f;
            for (int n = 0; n < (roule ? places.Length : 1); n++)
            {
                var e = places[n]; float2 q = e.Vers(p); float4 b = e.bornes + new float4(-EPAULE, -EPAULE, EPAULE, EPAULE); if (q.x <= b.x || q.x >= b.z || q.y <= b.y || q.y >= b.w) continue;
                float droite = q.y - b.y, gauche = b.w - q.y, x = n > 0 ? q.x : b.z; if (n > 0 || roule && b.z - q.x < math.min(droite, gauche))
                {
                    for (int k = 0; k < 2; k++) { float bord = gauche < droite == (k == 0) ? b.w : b.y; Vector2 ici = e.Ou(x, q.y + math.clamp(bord - q.y, -pas, pas)); if (!bute(e.Ou(x, bord)) && !bute(ici)) return ici; }
                    if (n > 0) return p; for (int k = 0; k < 3; k++) { Vector2 ici = e.Ou(x, q.y + (k == 0 ? 0 : k == 1 == gauche < droite ? -pas : pas)); if (!bute(ici)) return ici; }
                }
                var cotes = new[] { (droite, e.Ou(q.x, b.y)), (gauche, e.Ou(q.x, b.w)), (q.x - b.x, e.Ou(b.x, q.y)), (b.z - q.x, e.Ou(b.z, q.y)) }; Array.Sort(cotes, (m, o) => m.Item1.CompareTo(o.Item1)); foreach (var (mord, ici) in cotes) if (!bute(ici)) return ici; else if (mord < FROLE) return p; return p;
            }
            return p;
        }
        static bool Dans(Unity.Mathematics.float4 e, Vector3 l) => l.x > e.x - 0.35f && l.x < e.z + 0.35f && l.z > e.y - 0.35f && l.z < e.w + 0.35f;
    }
}
