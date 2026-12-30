using Unity.Mathematics;

namespace Forge.Montagne
{
    // Un trébuchet entre deux pierres : comment sont sa verge, sa fronde et sa corde à cet instant.
    public struct PoseDeTrebuchet
    {
        public float bras;      // l'angle du long bras au-dessus de l'arrière, en radians
        public float fronde;    // celui de la fronde, de l'avant vers le haut, depuis le bout du bras
        public float ecart;     // de combien elle pend à côté du bras, de 0 à 1 : vide, elle n'est plus prise que par une corde
        public bool chargee;    // un boulet est dans la poche
        public bool corde;      // le treuil tient le bras
    }

    // Le tir d'un trébuchet, dans son plan : u vers le mur, v vers le haut, depuis son axe. Une huche de treize tonnes tombe, le long bras monte, la fronde glisse dans sa goulotte, s'en lève et
    // fouette ; le boulet la quitte quand il part à quarante-cinq degrés ; puis le bras se balance jusqu'à se tenir debout, et le treuil le ramène. Calculé une fois : tous tirent du même geste.
    // Les longueurs sont celles des pièces du kit (3d/local3d/montagne/siege.py).
    public static class TirDeTrebuchet
    {
        public const float AXE = 6.2f, BRAS = 8.25f, SOUS_L_AXE = 0.0685f, FRONDE = 5.2f; // la hauteur de l'axe ; de lui au bout de l'ergot, qui est un peu plus bas ; de l'ergot au milieu de la poche
        public const float ARME = -0.7494f, DEBOUT = math.PI / 2;                          // l'angle du bras tenu par le treuil, et celui où il s'arrête
        public const float BALANCE = 18;                                                   // les secondes qu'il lui faut, depuis la détente, pour s'arrêter
        const float G = 9.81f, HUCHE = 13000, SA_DISTANCE = 1.95f, BOULET = 145, VERGE = 900, SON_MILIEU = 1.6f, POCHE = 8, FROTTE = 16000, SERRE = 9000, AIR = 0.6f; // en kilos, en mètres, en N·m·s
        const int PAR_SECONDE = 60, CALCUL = 1000;

        static float2[] table; static float part, parU, parV, vitesse;
        static readonly object verrou = new object();

        // Quand le boulet quitte la fronde, depuis la détente ; et où, depuis l'axe : u, v.
        public static float Part { get { Calculer(); return part; } }
        public static float2 OuIlPart { get { Calculer(); return new float2(parU, parV); } }
        public static float Vitesse { get { Calculer(); return vitesse; } } // à cet instant, en m/s

        // Le double pendule : la verge et sa huche d'un côté, la fronde au bout de l'autre. La poche glisse sur sa goulotte tant qu'elle appuie dessus.
        static void Calculer()
        {
            if (table != null) return;
            lock (verrou)
            {
                if (table != null) return; var t = new float2[(int)(BALANCE * PAR_SECONDE) + 1]; const double dt = 1.0 / CALCUL;
                double inertie = HUCHE * (SA_DISTANCE * SA_DISTANCE + 0.6) + VERGE * (121.0 / 12 + SON_MILIEU * SON_MILIEU), a = ARME, b = 0, va = 0, vb = 0, sol = BRAS * math.sin((double)ARME); bool lache = false;
                for (int k = 0, n = (int)(BALANCE * CALCUL); k <= n; k++)
                {
                    if (k % (CALCUL / PAR_SECONDE) == 0 && k / (CALCUL / PAR_SECONDE) < t.Length) t[k / (CALCUL / PAR_SECONDE)] = new float2((float)a, (float)b);
                    double m = lache ? POCHE : BOULET, s = math.sin(a + b), c = math.cos(a + b), aa = inertie + m * BRAS * BRAS, ab = m * BRAS * FRONDE * c, bb = m * FRONDE * FRONDE;
                    double fa = G * (HUCHE * SA_DISTANCE - VERGE * SON_MILIEU - m * BRAS) * math.cos(a) + m * BRAS * FRONDE * s * vb * vb, fb = m * BRAS * FRONDE * s * va * va - m * G * FRONDE * math.cos(b);
                    if (lache) { fa -= FROTTE * va + SERRE * math.tanh(va * 20); fb -= AIR * FRONDE * FRONDE * FRONDE * vb * math.abs(vb) + 25 * vb; }
                    double haut = BRAS * math.sin(a) + FRONDE * math.sin(b); if (!lache && haut < sol) { double f = math.max(0, 2e6 * (sol - haut) - 2e4 * (BRAS * math.cos(a) * va + FRONDE * math.cos(b) * vb)); fa += f * BRAS * math.cos(a); fb += f * FRONDE * math.cos(b); }
                    double det = aa * bb - ab * ab; va += (fa * bb - fb * ab) / det * dt; vb += (aa * fb - ab * fa) / det * dt; a += va * dt; b += vb * dt;
                    double u = BRAS * math.sin(a) * va - FRONDE * math.sin(b) * vb, v = BRAS * math.cos(a) * va + FRONDE * math.cos(b) * vb;
                    if (!lache && haut > 3 && u > 5 && v <= u) { lache = true; part = (float)((k + 1) * dt); parU = (float)(-BRAS * math.cos(a) + FRONDE * math.cos(b)); parV = (float)(BRAS * math.sin(a) + FRONDE * math.sin(b)); vitesse = (float)math.sqrt(u * u + v * v); }
                }
                table = t;
            }
        }

        // Où il en est, `depuis` secondes après la détente, quand il tire toutes les `tour` secondes : il se balance, on le ramène à force de bras, on couche la fronde et le boulet, il attend.
        // `muet` : il n'y a plus rien à battre, on le laisse debout.
        public static PoseDeTrebuchet A(float depuis, float tour, bool muet = false)
        {
            Calculer(); depuis = math.max(0, depuis); float f = math.min(depuis, BALANCE) * PAR_SECONDE; int k = math.min((int)f, table.Length - 2); float2 q = math.lerp(table[k], table[k + 1], math.saturate(f - k)); float vide = math.smoothstep(Part, Part + 1.2f, depuis);
            var p = new PoseDeTrebuchet { bras = q.x, fronde = q.y, ecart = vide, chargee = depuis < Part }; if (depuis <= BALANCE) return p;
            // La fronde finit de pendre, puis se couche derrière la poche qui touche terre à mesure que le bras descend.
            float ramene = muet ? 0 : Ramene(Moment(depuis, tour)); p.bras = math.lerp(DEBOUT, ARME, ramene); p.fronde = math.lerp(q.y, Couchee(p.bras), math.smoothstep(0, 4, depuis - BALANCE)); p.ecart = math.smoothstep(0.15f, 0.7f, p.bras); if (muet) return p;
            float moment = Moment(depuis, tour); p.corde = moment > AMARRE && moment < DETACHE; p.chargee = moment > CHARGE; return p;
        }

        // Les moments d'un tour, de 0 quand le bras s'est arrêté à 1 quand il part.
        public const float AMARRE = 0.05f, TIRE = 0.09f, TENU = 0.62f, CHARGE = 0.78f, DETACHE = 0.97f;
        public static float Moment(float depuis, float tour) => math.saturate((depuis - BALANCE) / math.max(1, tour - BALANCE));
        // Par à-coups : on tire, on cale, on reprend les barres.
        static float Ramene(float moment)
        {
            const float COUPS = 34; float x = math.saturate((moment - TIRE) / (TENU - TIRE)) * COUPS, n = math.floor(x); return math.min(1, (n + math.smoothstep(0, 0.62f, x - n)) / COUPS);
        }
        // La fronde pend du bras, puis traîne derrière lui : ses servants écartent la poche un peu avant qu'elle ne touche terre, et elle glisse sans à-coup.
        static float Couchee(float bras)
        {
            const float DOUX = 0.35f; float haut = BRAS * (math.sin(bras) - math.sin(ARME)) / FRONDE, pres = math.max(0, DOUX - math.abs(haut - 1)) / DOUX; return -2 * math.PI - math.asin(math.saturate(math.min(1, haut) - pres * pres * DOUX / 4));
        }

        // Comment lancer d'ici un boulet à quarante-cinq degrés pour qu'il frappe là ; et combien de temps il vole.
        public static (float3 vitesse, float duree) Vol(float3 de, float3 vers)
        {
            float3 e = vers - de; float d = math.length(e.xz), h = d * math.sqrt(G / (2 * math.max(0.1f, d - e.y))); return (new float3(e.x / d * h, h, e.z / d * h), d / h);
        }
        public static float3 EnVol(float3 de, float3 vitesse, float t) => de + vitesse * t - new float3(0, G / 2 * t * t, 0);
    }
}
