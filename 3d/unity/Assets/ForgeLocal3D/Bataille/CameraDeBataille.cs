using System;
using Forge.Interface;
using Forge.Montagne.Destruction;
using Unity.Mathematics;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem;

namespace Forge.Bataille
{
    // La caméra du champ : un point visé, un cap, une distance. Les flèches ou les quatre touches de gauche glissent, celles d'à côté tournent, la molette approche de ce que montre la
    // souris, ou de la troupe dont elle touche l'étiquette, le bouton du milieu tourne et penche. Plus elle descend, plus elle regarde droit devant : derrière les siens, on voit l'ennemi et l'horizon ; en bas, on est dans les rangs. Elle suit le relief et ne passe jamais sous terre.
    [RequireComponent(typeof(Camera))]
    public sealed class CameraDeBataille : MonoBehaviour
    {
        public const float PRES = 5, LOIN = 420, BAS = 3, HAUT = 80, MARGE = 1.3f, CHAMP = 45, TOUR = 85; const float SOUPLESSE = 10;
        public Func<float, float, float> sol, faite; // la hauteur du terrain ; celle du plus haut de ce qui s'y dresse, nulle quand rien ne s'y dresse
        public Func<Vector2?> designe;           // le point du champ dont parle la pièce de l'écran que touche la souris ; nul quand elle ne parle d'aucun
        public float2 portee = new float2(700, 500);
        public bool automatique;                // menée par une capture : ni clavier ni souris
        public Vector2 Vise { get; private set; } public float Cap { get; private set; } public float Distance { get; private set; } public float Penche { get; private set; }
        public float Inclinaison(float distance) => Inclinaison(distance, Penche);
        static float Inclinaison(float distance, float penche) => Mathf.Clamp(Mathf.Lerp(9, 42, Mathf.Pow(Mathf.InverseLerp(PRES, 300, distance), 1.35f)) + penche, BAS, HAUT);

        Camera vue; Vector2 viseVoulu; float capVoulu, distanceVoulue, pencheVoulu, solVise, dessus; bool placee;
        void Awake() { vue = GetComponent<Camera>(); if (Distance == 0) Aller(Vector2.zero, 0, 160, true); }

        // Seule entrée de la caméra : le joueur et les captures passent par elle. Elle borne tout.
        public void Aller(Vector2 vise, float cap, float distance, bool tout_de_suite = false, float? penche = null)
        {
            viseVoulu = new Vector2(Mathf.Clamp(vise.x, -portee.x, portee.x), Mathf.Clamp(vise.y, -portee.y, portee.y)); capVoulu = cap; distanceVoulue = Mathf.Clamp(distance, PRES, LOIN); if (penche is float p) pencheVoulu = Mathf.Clamp(p, -40, 45);
            if (tout_de_suite) { Vise = viseVoulu; Cap = capVoulu; Distance = distanceVoulue; Penche = pencheVoulu; placee = false; }
        }
        // Va voir cet endroit, du cap et de l'inclinaison les plus proches des siens d'où ni toit ni mur ne le cachent.
        const float ABORDS = 5, PAR_DEGRE_TOURNE = 0.02f, PAR_DEGRE_PENCHE = 0.03f, CACHE = 10; // les abords à voir aussi, en mètres ; ce que coûte de tourner, de pencher, et de ne rien voir
        public void Montrer(Vector2 ou, float distance, bool tout_de_suite = false)
        {
            float cap = capVoulu, penche = pencheVoulu, moindre = float.PositiveInfinity; distance = Mathf.Clamp(distance, PRES, LOIN);
            if (faite != null) foreach (float p in new[] { pencheVoulu, 0, 12, 24, 36, 45 }) for (int k = 0; k < 24; k++) { float tourne = (k + 1) / 2 * (k % 2 == 0 ? 15 : -15), cout = Mathf.Abs(tourne) * PAR_DEGRE_TOURNE + Mathf.Abs(p - pencheVoulu) * PAR_DEGRE_PENCHE; if (cout >= moindre) continue; cout += CACHE * Cachee(ou, capVoulu + tourne, distance, p); if (cout < moindre) { moindre = cout; cap = capVoulu + tourne; penche = p; } }
            Aller(ou, cap, distance, tout_de_suite, penche);
        }
        // La part de cet endroit et de ses abords que cacherait, vue de là, ce qui se dresse. Lui compte autant qu'eux.
        float Cachee(Vector2 ou, float cap, float distance, float penche)
        {
            var tour = Quaternion.Euler(Inclinaison(distance, penche), cap, 0); var oeil = Au(ou, tour, distance); oeil.y = Mathf.Max(oeil.y, Faite(oeil.x, oeil.z) + MARGE); float cachee = 0;
            for (int k = 0; k < 5; k++)
            {
                float a = k * Mathf.PI / 2, x = ou.x + (k < 4 ? ABORDS * Mathf.Cos(a) : 0), z = ou.y + (k < 4 ? ABORDS * Mathf.Sin(a) : 0); var but = new Vector3(x, Faite(x, z) + 1, z); float loin = Vector3.Distance(oeil, but);
                for (float d = 0; d < loin - 2;) { var p = Vector3.Lerp(oeil, but, d / loin); if (p.y < Faite(p.x, p.z)) { cachee += k < 4 ? 0.125f : 0.5f; break; } d += Mathf.Max(DU_TOIT, (p.y - Sol(p.x, p.z) - TOITS) * 0.4f); }
            }
            return cachee;
        }
        Vector3 Au(Vector2 ou, Quaternion tour, float distance) => new Vector3(ou.x, Sol(ou.x, ou.y) + 1.6f, ou.y) + tour * Vector3.back * distance;

        // La molette, un cran ou une part de cran : elle approche de ce qu'on montre, et y avance encore quand la caméra est au plus près ; elle s'éloigne tout droit.
        public void Approcher(float crans, Vector2? montre, bool tout_de_suite = false) { float part = Mathf.Pow(0.82f, crans); Aller(crans > 0 && montre is Vector2 p ? Vector2.Lerp(p, viseVoulu, part) : viseVoulu, capVoulu, distanceVoulue * part, tout_de_suite); }
        // Tous les crans d'une main immobile approchent de ce que la souris montrait au premier : l'image glisse sous elle à mesure qu'on descend, et ce qui s'y trouve ensuite est bien plus loin.
        const float IMMOBILE = 8, ELAN = 0.8f; Vector2? but; Vector2 prise; float dernier = float.NegativeInfinity; // en points de l'écran, en secondes
        public void Rouler(float crans, Vector2 ici, float instant, bool tout_de_suite = false)
        {
            if (crans < 0 || but == null || instant - dernier > ELAN || Vector2.Distance(ici, prise) > IMMOBILE)
            {
                bool surLInterface = EventSystem.current != null && EventSystem.current.IsPointerOverGameObject(); but = surLInterface ? designe?.Invoke() : SousLaSouris(ici, out var p) ? new Vector2(p.x, p.z) : Devant(ici); prise = ici; if (surLInterface && but == null) return;
            }
            dernier = instant; Approcher(crans, but, tout_de_suite);
        }
        // La souris est sur le ciel : on va de ce côté-là.
        Vector2 Devant(Vector2 ecran) { var d = vue.ScreenPointToRay(ecran).direction; return Vise + new Vector2(d.x, d.z).normalized * Mathf.Max(80, 2 * Distance); }
        float Sol(float x, float z) => sol != null ? sol(x, z) : 0; float Faite(float x, float z) => faite != null ? faite(x, z) : Sol(x, z);
        const float TOITS = 30, DU_TOIT = 0.7f; // plus haut que tout ce qui se dresse, et ce que le regard y avance d'un coup : une maison ou un mur mince ne se traverse pas

        // Ce que la souris montre du terrain ou de ce qui s'y dresse, à cette hauteur au-dessus de lui : on suit le rayon jusqu'à passer dessous.
        public bool SousLaSouris(Vector2 ecran, out Vector3 point, float hauteur = 0)
        {
            var rayon = vue.ScreenPointToRay(ecran); float avant = 0, d = 0.5f; point = default;
            for (int i = 0; i < 1500 && d < 2600; i++)
            {
                var p = rayon.GetPoint(d); float reste = p.y - Faite(p.x, p.z) - hauteur;
                if (reste < 0) { for (int k = 0; k < 12; k++) { float m = (avant + d) / 2; var q = rayon.GetPoint(m); if (q.y < Faite(q.x, q.z) + hauteur) d = m; else avant = m; } point = rayon.GetPoint(d); return true; }
                avant = d; float libre = faite == null ? reste : p.y - Sol(p.x, p.z) - TOITS; d += Mathf.Max(faite == null ? 0.25f : DU_TOIT, libre * 0.4f);
            }
            return false;
        }

        void LateUpdate()
        {
            if (sol == null) return; float dt = Mathf.Min(0.1f, Time.unscaledDeltaTime); if (!automatique) Ecouter(dt);
            float t = 1 - Mathf.Exp(-SOUPLESSE * dt); Vise = Vector2.Lerp(Vise, viseVoulu, t); Cap = Mathf.LerpAngle(Cap, capVoulu, t); Distance = Mathf.Lerp(Distance, distanceVoulue, t); Penche = Mathf.Lerp(Penche, pencheVoulu, t); Poser(dt);
        }

        void Ecouter(float dt)
        {
            // Le clavier est à ce que le joueur écrit tant qu'il écrit, et à Windows quand Alt est tenue. Les touches sont prises à leur place : ZQSD et A, E sur un clavier français, WASD et Q, E sur un autre.
            var k = Keyboard.current; if (k != null && (EcranDuPays.Saisie || k.altKey.isPressed || k.ctrlKey.isPressed)) k = null; var souris = Mouse.current; Vector2 glisse = Vector2.zero; float tourne = 0;
            if (k != null)
            {
                if (k.upArrowKey.isPressed || k.wKey.isPressed) glisse.y++; if (k.downArrowKey.isPressed || k.sKey.isPressed) glisse.y--; if (k.leftArrowKey.isPressed || k.aKey.isPressed) glisse.x--; if (k.rightArrowKey.isPressed || k.dKey.isPressed) glisse.x++; if (k.qKey.isPressed) tourne--; if (k.eKey.isPressed) tourne++;
            }
            float cap = capVoulu + tourne * TOUR * dt, distance = distanceVoulue, crans = 0, penche = pencheVoulu; Vector2 vise = viseVoulu; Glisser(ref vise, cap, glisse.normalized * (Mathf.Max(24, distance) * (k != null && k.shiftKey.isPressed ? 1.9f : 0.85f) * dt));
            if (souris != null)
            {
                var d = souris.delta.ReadValue(); if (souris.middleButton.isPressed) { cap += d.x * 0.17f; penche -= d.y * 0.13f; }
                float molette = souris.scroll.ReadValue().y; crans = Mathf.Abs(molette) >= 20 ? molette / 120 : molette;
            }
            Aller(vise, cap, distance, false, penche); if (glisse != Vector2.zero || tourne != 0) but = null; if (crans != 0) Rouler(crans, souris.position.ReadValue(), Time.unscaledTime);
        }
        static void Glisser(ref Vector2 vise, float cap, Vector2 pas) { float a = cap * Mathf.Deg2Rad, s = Mathf.Sin(a), c = Mathf.Cos(a); vise += new Vector2(pas.x * c + pas.y * s, -pas.x * s + pas.y * c); }

        void Poser(float dt)
        {
            float ici = Sol(Vise.x, Vise.y); solVise = placee ? Mathf.Lerp(solVise, ici, 1 - Mathf.Exp(-6 * dt)) : ici; var tour = Quaternion.Euler(Inclinaison(Distance), Cap, 0); var p = new Vector3(Vise.x, solVise + 1.6f, Vise.y) + tour * Vector3.back * Distance;
            float manque = 0; for (int j = -1; j <= 1; j++) for (int i = -1; i <= 1; i++) manque = Mathf.Max(manque, Faite(p.x + i * 1.5f, p.z + j * 1.5f) + MARGE - p.y); dessus = placee ? Mathf.Max(manque, Mathf.Lerp(dessus, manque, 1 - Mathf.Exp(-5 * dt))) : manque; p.y += dessus; placee = true;
            if (EffetsDestruction.Instance is EffetsDestruction fracas && fracas != null) { p += tour * fracas.DecallageCameraSecousse; tour *= Quaternion.Euler(fracas.RotationCameraSecousse); } // un mur qui tombe se sent
            transform.SetPositionAndRotation(p, tour); vue.fieldOfView = CHAMP;
        }
    }
}
