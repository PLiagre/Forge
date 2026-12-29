using System;
using Unity.Mathematics;

namespace Forge.Montagne
{
    // Un os d'une bête : où est son origine, et comment il a tourné depuis le repos.
    public struct Os { public float3 ou; public quaternion tourne; }

    // Le sol sous une bête, le long de son corps : une marche ne la fait pas sauter, elle la monte un pied après l'autre.
    public struct Assise
    {
        public float3 ou; public float pente, devers; // le milieu de son tronc, au sol ; ce qui monte devant elle, et à sa gauche, en radians

        public static Assise De(float2 ou, float2 sens, Func<float2, float> altitude)
        {
            const int N = 6; const float PAS = 0.1f, FLANC = 0.2f; float2 cote = Attelage.Gauche(sens) * FLANC; float haut = 0, monte = 0, verse = 0, carre = 0;
            for (int k = -N; k <= N; k++) { float x = k * PAS, g = altitude(ou + sens * x + cote), d = altitude(ou + sens * x - cote); haut += g + d; monte += x * (g + d) / 2; verse += g - d; carre += x * x; }
            return new Assise { ou = new float3(ou.x, haut / (4 * N + 2), ou.y), pente = math.atan(monte / carre), devers = math.atan(verse / (2 * N + 1) / (2 * FLANC)) };
        }
    }

    // Le pas d'un cheval de trait, à quatre temps. Chaque sabot se pose là où le corps passera au milieu de son appui, et n'en bouge plus
    // qu'il ne le lève : il ne glisse pas, même quand l'attelage tourne. Tout se compte dans le repère de la pièce `attelage_cheval` : x à
    // gauche, y en haut, et l'avant vers −z. Rien ici ne touche au décor : un essai le joue seul.
    public static class PasDuCheval
    {
        public const float FOULEE = 1.32f, APPUI = 0.62f; // les mètres d'une foulée au pas ; la part d'une foulée où un pied porte
        // La foulée raccourcit quand la bête ralentit : elle finit en piétinant, elle ne se fige pas en l'air.
        public static float Foulee(float allure) => FOULEE * (0.45f + 0.55f * math.saturate(allure / 0.9f));

        public const int TRONC = 0, ENCOLURE = 1, NUQUE = 2, TETE = 3, QUEUE = 4, FOUET = 5, PATTES = 6, OS = 18; // puis trois os par patte : du haut, du bas, du pied
        const int ARRIERE_GAUCHE = 0, AVANT_GAUCHE = 1, ARRIERE_DROIT = 2, AVANT_DROIT = 3; // dans l'ordre où ils se posent, un quart de foulée de l'un à l'autre

        // Les jointures au repos : le haut du bras, le genou, le boulet, le milieu du sabot ; puis la hanche, le jarret, le boulet, le sabot.
        static readonly float3[] AVANT = { new float3(0.142f, 1.04f, -0.45f), new float3(0.1334f, 0.535f, -0.47f), new float3(0.1334f, 0.18f, -0.465f), new float3(0.1334f, 0, -0.52f) };
        static readonly float3[] ARRIERE = { new float3(0.150f, 1.10f, 0.40f), new float3(0.138f, 0.565f, 0.622f), new float3(0.138f, 0.185f, 0.583f), new float3(0.138f, 0, 0.525f) };
        static readonly float3 GARROT = new float3(0, 1.21f, -0.56f), COU = new float3(0, 1.42f, -0.85f), OREILLES = new float3(0, 1.595f, -1.12f), CROUPE = new float3(0, 1.285f, 0.70f), POINTE = new float3(0, 0.98f, 0.80f);
        public static readonly float3 MORS = new float3(0.070f, 1.247f, -1.397f); // au repos, l'anneau de gauche de son mors : là se prend la longe
        const float PINCE = 0.10f, TALON = 0.06f; // du milieu d'un sabot à sa pince, sur laquelle il bascule, et à son talon

        static bool Devant(int patte) => (patte & 1) == 1;
        static float3 Jointure(int patte, int k) { var p = (Devant(patte) ? AVANT : ARRIERE)[k]; if (patte >= ARRIERE_DROIT) p.x = -p.x; return p; }
        // L'origine d'un os au repos.
        public static float3 Repos(int os) => os < PATTES ? os == TRONC ? new float3(0, 1.1f, 0) : os == ENCOLURE ? GARROT : os == NUQUE ? COU : os == TETE ? OREILLES : os == QUEUE ? CROUPE : POINTE : Jointure((os - PATTES) / 3, (os - PATTES) % 3);

        // ---------- La peau ----------

        // Les deux os qui portent un point de la peau ou du harnais, et la part du second.
        public static void Porter(float3 v, out int a, out int b, out float part)
        {
            a = b = TRONC; part = 0; float x = math.abs(v.x);
            if (v.z > 0.70f && x < 0.08f && v.y < 1.34f) { if (v.y > 1.16f) { b = QUEUE; part = math.smoothstep(0.69f, 0.76f, v.z); } else { a = QUEUE; b = FOUET; part = math.smoothstep(1.06f, 0.90f, v.y); } return; }
            if (v.z < -0.42f && v.y > 0.98f)
            {
                float3 d1 = math.normalize(COU - GARROT), d2 = math.normalize(OREILLES - COU), d3 = new float3(0, -0.128f, -0.99f); float t1 = math.dot(v - GARROT, d1), t2 = math.dot(v - COU, math.normalize(d1 + d2)), t3 = v.y > OREILLES.y + 0.03f && v.z < -1.02f ? 1 : math.dot(v - OREILLES, d3);
                if (t3 > -0.08f) { a = NUQUE; b = TETE; part = math.smoothstep(-0.08f, 0.05f, t3); } else if (t2 > -0.12f) { a = ENCOLURE; b = NUQUE; part = math.smoothstep(-0.12f, 0.12f, t2); } else if (t1 > -0.18f) { b = ENCOLURE; part = math.smoothstep(-0.18f, 0.14f, t1); }
                if (b != TRONC) return;
            }
            bool devant = v.z < 0; int patte = devant ? v.x > 0 ? AVANT_GAUCHE : AVANT_DROIT : v.x > 0 ? ARRIERE_GAUCHE : ARRIERE_DROIT, os = PATTES + patte * 3; float3 haut = Jointure(patte, 0), genou = Jointure(patte, 1), boulet = Jointure(patte, 2);
            // Du ventre à l'épaule, la peau passe du tronc à la patte ; sous le ventre elle est toute à la patte.
            float axe = v.y > genou.y ? math.lerp(genou.z, devant ? haut.z : 0.47f, math.saturate((v.y - genou.y) / (0.95f - genou.y))) : genou.z, loin = math.abs(v.z - axe), dessus = devant ? math.smoothstep(0.62f, 1.10f, v.y) : math.smoothstep(0.66f, 1.18f, v.y);
            float tient = 1 - dessus; tient *= math.lerp(1, (1 - math.smoothstep(devant ? 0.13f : 0.20f, devant ? 0.26f : 0.34f, loin)) * math.smoothstep(0, 0.10f, x), math.smoothstep(0.64f, 0.75f, v.y));
            if (v.y > genou.y + 0.08f) { b = os; part = tient; return; }
            if (v.y > genou.y - 0.08f) { a = os; b = os + 1; part = math.smoothstep(genou.y + 0.08f, genou.y - 0.08f, v.y); return; }
            a = os + 1; b = os + 2; part = math.smoothstep(boulet.y + 0.035f, boulet.y - 0.035f, v.y);
        }

        // ---------- La marche ----------

        // Où en est la bête : à la foulée `f` de `roule`, ou arrêtée si `roule` est nul, sur cette assise, tournée vers `sens`. `allure` : ce
        // qu'elle avance, m/s. `heure` : de quoi remuer la tête et la queue. Les os se donnent autour du milieu de son tronc, au sol, dans le
        // repère de la pièce ; `altitude` : le sol d'un point.
        public static void Poser(Roulage roule, float f, float allure, float heure, in Assise assise, float2 sens, Func<float2, float> altitude, Os[] os)
        {
            float3 ou = assise.ou; float2 gauche = Attelage.Gauche(sens); float vif = math.saturate(allure / 0.5f), rond = 2 * math.PI * f, pente = assise.pente, devers = assise.devers * 0.4f; float total = roule == null ? 0 : roule.foulees[roule.foulees.Length - 1];
            float3 Ici(float2 p, float h) { float2 d = p - ou.xz; return new float3(math.dot(d, gauche), h - ou.y, -math.dot(d, sens)); }

            // Le tronc suit la pente ; à chaque pas il monte et descend d'un rien, et roule d'un pied sur l'autre.
            var t = math.mul(quaternion.RotateX(pente + 0.034f * vif * math.sin(2 * rond + 0.8f)), quaternion.RotateZ(devers + 0.020f * vif * math.sin(rond + 0.4f))); float3 centre = Repos(TRONC) + new float3(0.010f * vif * math.sin(rond), 0.008f * vif * math.sin(2 * rond - 0.5f) - 0.018f * vif, 0); float3 Tronc(float3 p) => centre + math.mul(t, p - Repos(TRONC));
            os[TRONC] = new Os { ou = centre, tourne = t };

            // L'encolure se plie dans le tour, et balance au pas ; à l'arrêt la bête baisse la tête, la relève, regarde d'un côté puis de l'autre.
            float tour = 0; if (roule != null) { roule.Bete(f + 1.7f, out var loin); tour = math.clamp(math.atan2(sens.x * loin.y - sens.y * loin.x, math.dot(sens, loin)), -0.55f, 0.55f); } float calme = 1 - vif;
            float regard = -tour / 3 + calme * 0.10f * math.sin(heure * 0.23f) * math.sin(heure * 0.071f + 1), balance = vif * 0.055f * math.sin(2 * rond + 2.3f) - calme * (0.07f + 0.09f * math.sin(heure * 0.17f + 0.5f)) - 0.03f * vif;
            var q = math.mul(t, math.mul(quaternion.RotateY(regard), quaternion.RotateX(balance))); float3 p1 = Tronc(GARROT), p2 = p1 + math.mul(q, COU - GARROT); os[ENCOLURE] = new Os { ou = p1, tourne = q };
            q = math.mul(q, math.mul(quaternion.RotateY(regard), quaternion.RotateX(balance * 0.6f))); os[NUQUE] = new Os { ou = p2, tourne = q }; float3 p3 = p2 + math.mul(q, OREILLES - COU); q = math.mul(q, math.mul(quaternion.RotateY(regard), quaternion.RotateX(-balance * 1.1f + calme * 0.05f * math.sin(heure * 0.61f)))); os[TETE] = new Os { ou = p3, tourne = q };
            float fouet = 0.10f * math.sin(heure * 1.9f) * (0.4f + 0.6f * math.saturate(math.sin(heure * 0.37f) * 2)) + 0.09f * vif * math.sin(rond); q = math.mul(t, quaternion.RotateZ(fouet)); float3 c1 = Tronc(CROUPE); os[QUEUE] = new Os { ou = c1, tourne = q }; os[FOUET] = new Os { ou = c1 + math.mul(q, POINTE - CROUPE), tourne = math.mul(q, math.mul(quaternion.RotateZ(fouet * 1.6f), quaternion.RotateX(-0.05f * vif * math.sin(2 * rond)))) };

            for (int patte = 0; patte < 4; patte++)
            {
                bool devant = Devant(patte); float3 haut0 = Jointure(patte, 0), genou0 = Jointure(patte, 1), boulet0 = Jointure(patte, 2), sabot0 = Jointure(patte, 3);
                float2 pose = ou.xz - sens * sabot0.z + gauche * sabot0.x, cap = sens, va = pose, vers = sens; float appui = 0, vole = -1; if (roule != null) Pied(roule, f, total, patte, out pose, out cap, out va, out vers, out appui, out vole); float leve = 0, bascule = math.radians(46) * math.smoothstep(0.74f, 1, appui);
                float2 ici = pose; float bout = Plante(pose, cap, altitude, out float penche); if (vole >= 0)
                {
                    float e = math.smoothstep(0, 1, vole), la = Plante(va, vers, altitude, out float plusLoin); ici = math.lerp(pose, va, e); cap = math.normalizesafe(math.lerp(cap, vers, e), sens); leve = (devant ? 0.09f : 0.075f) * 4 * vole * (1 - vole) * (1.2f - 0.4f * vole); bout = math.lerp(bout, la, e); penche = math.lerp(penche, plusLoin, e);
                    bascule = math.radians(46) * (1 - math.smoothstep(0.35f, 0.95f, vole)) + math.radians(devant ? 34 : 24) * math.sin(math.PI * math.saturate(vole / 0.9f));
                }
                // Le sabot bascule sur sa pince, qui ne quitte pas le sol tant qu'il porte ; le boulet suit.
                float2 pince = ici + cap * PINCE; bout = math.max(bout + leve * vif, vole < 0 ? float.MinValue : altitude(pince)); penche -= bascule * vif; math.sincos(penche, out float s, out float c); float recule = sabot0.z - PINCE - boulet0.z; float3 boulet = Ici(pince + cap * (recule * c - boulet0.y * s), bout + boulet0.y * c + recule * s), haut = Tronc(haut0);
                float3 loin = boulet - Tronc(boulet0); haut += new float3(loin.x * 0.5f, 0, loin.z) * (devant ? 0.23f : 0.14f); // l'épaule et la hanche accompagnent le pied

                // Le genou ploie vers l'avant, le jarret vers l'arrière. Un pied qui porte tient sa patte droite, et c'est l'épaule qui glisse ;
                // elle cède quand le talon se lève.
                float l1 = math.distance(haut0, genou0), l2 = math.distance(genou0, boulet0), droite = math.distance(haut0, boulet0), d = math.distance(haut, boulet); float3 axe = (boulet - haut) / d; float porte = vole < 0 ? 1 - math.smoothstep(0.6f, 0.95f, appui) : math.smoothstep(0.86f, 1, vole);
                float glisse = devant ? math.max(d - (l1 + l2) * 0.9995f, 0) + math.min(d - droite, 0) * porte : math.max(d - (l1 + l2) * 0.985f, 0) + math.min(d - droite, 0) * porte * 0.6f; haut += axe * glisse; d -= glisse;
                float a = (l1 * l1 - l2 * l2 + d * d) / (2 * d), h = math.sqrt(math.max(0, l1 * l1 - a * a)); float3 plie = new float3(0, 0, devant ? -1 : 1); plie = math.normalize(plie - axe * math.dot(plie, axe)); float3 genou = haut + axe * a + plie * h;
                int k = PATTES + patte * 3; os[k] = new Os { ou = haut, tourne = Tourner(genou0 - haut0, genou - haut) }; os[k + 1] = new Os { ou = genou, tourne = Tourner(boulet0 - genou0, boulet - genou) };
                float ecart = math.atan2(cap.x * sens.y - cap.y * sens.x, math.dot(cap, sens)); os[k + 2] = new Os { ou = boulet, tourne = math.mul(quaternion.RotateY(ecart), quaternion.RotateX(penche)) };
            }
        }

        // La hauteur de la pince d'un sabot posé là, et de combien il penche, pour que ni elle ni le talon ne s'enfoncent.
        static float Plante(float2 ou, float2 cap, Func<float2, float> altitude, out float penche)
        {
            const float LONG = PINCE + TALON; float bout = altitude(ou + cap * PINCE), talon = altitude(ou - cap * TALON); penche = math.clamp(math.atan2(bout - talon, LONG), -0.35f, 0.35f); return math.max(bout, talon + LONG * math.tan(penche));
        }

        // Un pied à la foulée `f` : où il est posé, et tourné comment ; où il se posera ; où il en est de son appui, de 0 à 1 ; où il en est en
        // l'air, de 0 à 1, ou −1 s'il porte. Au départ et à l'arrivée, les quatre pieds sont sous le corps.
        static void Pied(Roulage r, float f, float total, int patte, out float2 ou, out float2 cap, out float2 va, out float2 vers, out float appui, out float vole)
        {
            float part = patte * 0.25f, n = math.floor(f - part), pose = n + part, leve = pose + APPUI; ou = Empreinte(r, pose, total, patte, out cap); va = ou; vers = cap; vole = -1; appui = pose <= 0 || leve >= total ? 0 : math.saturate((f - pose) / APPUI); if (pose <= 0 && leve > 0 && leve < total) appui = math.saturate(f / leve);
            float de = math.max(leve, 0), a = math.min(pose + 1, total); if (f < de || leve >= total || a <= de) return; va = Empreinte(r, pose + 1, total, patte, out vers); vole = math.saturate((f - de) / (a - de)); appui = 1;
        }
        static float2 Empreinte(Roulage r, float pose, float total, int patte, out float2 cap)
        {
            float leve = pose + APPUI; bool repos = pose <= 0 || leve >= total; float2 corps = r.Bete(pose <= 0 ? 0 : leve >= total ? total : pose + APPUI / 2, out cap); var s = Jointure(patte, 3); return corps + cap * (-s.z + (repos || Devant(patte) ? 0 : 0.09f)) + Attelage.Gauche(cap) * s.x;
        }
        // Où porte un pied, et s'il porte : de quoi vérifier qu'il ne glisse pas.
        public static bool Porte(Roulage r, float f, int patte, out float2 ou) { Pied(r, f, r.foulees[r.foulees.Length - 1], patte, out ou, out _, out _, out _, out _, out float vole); return vole < 0; }

        static quaternion Tourner(float3 de, float3 vers)
        {
            de = math.normalize(de); vers = math.normalize(vers); float c = math.dot(de, vers); if (c < -0.9999f) return quaternion.RotateX(math.PI); return math.normalize(new quaternion(new float4(math.cross(de, vers), 1 + c)));
        }
    }
}
