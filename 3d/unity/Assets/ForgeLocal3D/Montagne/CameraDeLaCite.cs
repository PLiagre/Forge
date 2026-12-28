using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem;
using Forge.Interface;

namespace Forge.Montagne
{
    // La caméra de la cité : un point visé au sol, un cap, une inclinaison, une distance. ZQSD, WASD ou les flèches glissent ; la
    // molette approche de ce que montre la souris ; le bouton droit tourne ; celui du milieu tire le terrain ; F rend la vue
    // d'ensemble. Tab descend marcher dans la rue, Tab encore remonte. Elle suit le relief et ne passe jamais sous terre.
    [RequireComponent(typeof(Camera))]
    public sealed class CameraDeLaCite : MonoBehaviour
    {
        public const float PRES = 9, LOIN = 900, BAS = 6, HAUT = 82, MARGE = 1.4f, PORTEE = 780, CHAMP = 48;
        public VilleDeMontagne ville;
        public bool automatique; // pilotée par une capture : ni clavier ni souris
        // Où poser le pied en descendant marcher, et de quel cap regarder, d'après le point visé et le cap de la vue. Nul : au point visé, tel qu'on le regardait.
        public System.Func<Vector2, float, (Vector2 ou, float cap)> Rue;
        public Vector3 Vise { get; private set; }
        public float Cap { get; private set; }
        public float Inclinaison { get; private set; }
        public float Distance { get; private set; }
        public bool Marche => promeneur != null && promeneur.enabled;

        // Où l'on arrive : la ville entière, son château et la vallée, depuis le sud-est.
        static readonly (Vector3 vise, float cap, float inclinaison, float distance) ENSEMBLE = (new Vector3(20, 0, 20), 316, 27, 430);
        const float SOUPLESSE = 11;
        PromeneurDeMontagne promeneur; Camera vue; Vector3 viseVoulu; float capVoulu, inclinaisonVoulue, distanceVoulue; bool placee;

        void Awake()
        {
            vue = GetComponent<Camera>(); promeneur = GetComponent<PromeneurDeMontagne>(); if (promeneur != null) promeneur.enabled = false;
            VueDEnsemble(true);
        }

        public void VueDEnsemble(bool tout_de_suite) { if (Marche) Remonter(); Aller(ENSEMBLE.vise, ENSEMBLE.cap, ENSEMBLE.inclinaison, ENSEMBLE.distance, tout_de_suite); }

        // Seule entrée de la caméra : le joueur, F et les captures passent par elle. Elle borne tout.
        public void Aller(Vector3 vise, float cap, float inclinaison, float distance, bool tout_de_suite = false)
        {
            viseVoulu = new Vector3(Mathf.Clamp(vise.x, -PORTEE, PORTEE), 0, Mathf.Clamp(vise.z, -PORTEE, PORTEE)); capVoulu = cap;
            inclinaisonVoulue = Mathf.Clamp(inclinaison, BAS, HAUT); distanceVoulue = Mathf.Clamp(distance, PRES, LOIN);
            if (tout_de_suite) { Vise = viseVoulu; Cap = capVoulu; Inclinaison = inclinaisonVoulue; Distance = distanceVoulue; placee = false; }
        }

        float Sol(float x, float z) => ville != null && ville.Sol != null && ville.Sol.Largeur > 0 ? ville.Sol.Hauteur(x, z) : 0;

        // Le point du sol sous la souris : on suit le rayon jusqu'à passer sous terre.
        public bool SousLaSouris(Vector2 ecran, out Vector3 point)
        {
            var rayon = vue.ScreenPointToRay(ecran); float avant = 0, d = 1; point = default;
            for (int i = 0; i < 400 && d < 3000; i++)
            {
                var p = rayon.GetPoint(d); float dessus = p.y - Sol(p.x, p.z);
                if (dessus < 0)
                {
                    for (int k = 0; k < 12; k++) { float m = (avant + d) / 2; var q = rayon.GetPoint(m); if (q.y < Sol(q.x, q.z)) d = m; else avant = m; }
                    point = rayon.GetPoint(d); return true;
                }
                avant = d; d += Mathf.Max(0.25f, dessus * 0.4f);
            }
            return false;
        }

        public void Basculer() { if (promeneur == null) return; if (Marche) Remonter(); else Descendre(); }
        void Descendre()
        {
            var vise = new Vector2(Vise.x, Vise.z); var (ou, cap) = Rue != null ? Rue(vise, Cap) : (vise, Cap); promeneur.enabled = true; var o = new Vector3(ou.x, Sol(ou.x, ou.y) + PromeneurDeMontagne.OEIL, ou.y); promeneur.Placer(o, o + Quaternion.Euler(0, cap, 0) * Vector3.forward); vue.fieldOfView = 58;
        }
        void Remonter() { promeneur.enabled = false; var p = transform.position; Aller(p, transform.eulerAngles.y, inclinaisonVoulue, Mathf.Min(distanceVoulue, 90), true); }

        void LateUpdate()
        {
            if (automatique || ville == null || ville.Sol == null || ville.Sol.Largeur <= 0) return;
            // Le clavier est à ce que le joueur écrit tant qu'il écrit, et à Windows quand Alt est tenue.
            var k = Keyboard.current; if (k != null && (EcranDuPays.Saisie || k.altKey.isPressed)) k = null; var souris = Mouse.current;
            if (k != null && k.tabKey.wasPressedThisFrame) Basculer();
            if (k != null && k.fKey.wasPressedThisFrame) VueDEnsemble(false);
            if (Marche) return;
            float dt = Time.unscaledDeltaTime; var glisse = Vector3.zero; bool surLInterface = EventSystem.current != null && EventSystem.current.IsPointerOverGameObject();
            if (k != null)
            {
                if (k.upArrowKey.isPressed || k.zKey.isPressed || k.wKey.isPressed) glisse.z++;
                if (k.downArrowKey.isPressed || k.sKey.isPressed) glisse.z--;
                if (k.leftArrowKey.isPressed || k.qKey.isPressed || k.aKey.isPressed) glisse.x--;
                if (k.rightArrowKey.isPressed || k.dKey.isPressed) glisse.x++;
            }
            Vector3 vise = viseVoulu + Quaternion.Euler(0, capVoulu, 0) * glisse.normalized * (distanceVoulue * 0.75f * dt); float cap = capVoulu, inclinaison = inclinaisonVoulue, distance = distanceVoulue;
            if (souris != null)
            {
                var d = souris.delta.ReadValue();
                if (souris.middleButton.isPressed) vise += Quaternion.Euler(0, cap, 0) * new Vector3(-d.x, 0, -d.y) * (distance * 0.0012f);
                if (souris.rightButton.isPressed) { cap += d.x * 0.18f; inclinaison -= d.y * 0.16f; }
                float molette = surLInterface ? 0 : souris.scroll.ReadValue().y, crans = Mathf.Abs(molette) >= 20 ? molette / 120 : molette;
                if (crans != 0)
                {
                    float avant = distance; distance = Mathf.Clamp(distance * Mathf.Pow(0.84f, crans), PRES, LOIN);
                    // On approche de ce qu'on montre : le point sous la souris reste sous la souris.
                    if (SousLaSouris(souris.position.ReadValue(), out var p)) { p.y = 0; vise = Vector3.LerpUnclamped(p, new Vector3(vise.x, 0, vise.z), distance / avant); }
                }
            }
            Aller(vise, cap, inclinaison, distance);
            float t = 1 - Mathf.Exp(-SOUPLESSE * dt);
            Vise = Vector3.Lerp(Vise, viseVoulu, t); Cap = Mathf.LerpAngle(Cap, capVoulu, t); Inclinaison = Mathf.Lerp(Inclinaison, inclinaisonVoulue, t); Distance = Mathf.Lerp(Distance, distanceVoulue, t);
            Poser(dt);
        }

        float solVise, dessus;
        void Poser(float dt)
        {
            // Le relief se suit en souplesse : franchir la falaise ne fait pas sauter l'image.
            float sol = Sol(Vise.x, Vise.z); solVise = placee ? Mathf.Lerp(solVise, sol, 1 - Mathf.Exp(-6 * dt)) : sol;
            var tour = Quaternion.Euler(Inclinaison, Cap, 0); var p = new Vector3(Vise.x, solVise + 1.5f, Vise.z) + tour * Vector3.back * Distance;
            float manque = 0; for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) manque = Mathf.Max(manque, Sol(p.x + i * 2, p.z + j * 2) + MARGE - p.y);
            dessus = placee ? Mathf.Max(manque, Mathf.Lerp(dessus, manque, 1 - Mathf.Exp(-5 * dt))) : manque; p.y += dessus; placee = true;
            transform.SetPositionAndRotation(p, tour); vue.fieldOfView = CHAMP;
        }
    }
}
