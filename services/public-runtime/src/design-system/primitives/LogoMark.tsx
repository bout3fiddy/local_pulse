import { mergeProps } from "solid-js";

interface LogoMarkProps {
  readonly size?: number;
  readonly class?: string;
  readonly title?: string;
}

const VIEW_BOX = "383 378 1293 1293";
const SQUARE_TRANSFORM = "matrix(1.1014 0 0 1 -104.4 0)";

const PATH_TOP =
  "M 641.297 378.426 C 645.015 378.257 648.734 378.14 652.455 378.076 C 697.145 377.847 741.836 378.421 786.506 379.798 C 887.662 382.186 988.628 385.926 1089.75 388.994 C 1171.88 391.486 1254.55 389.261 1336.74 389.772 C 1381.74 390.052 1423.22 387.815 1467.97 394.247 C 1617.69 415.77 1609.59 546.483 1604.9 663.763 C 1602.89 708.658 1601.25 753.57 1599.99 798.492 C 1598.83 860.039 1600.03 922.216 1600.72 983.768 C 1601.04 1012.33 1602.77 1040.97 1602.93 1069.49 C 1516.3 1041.46 1425.84 1048.05 1356.76 1113.41 C 1322.67 1144 1281.95 1217.15 1227.06 1206.3 C 1152.93 1191.65 1131.91 1061.35 1119.92 1000.74 C 1109.86 949.559 1100.52 898.234 1091.91 846.784 L 1070.19 719.607 C 1064.08 683.71 1057.78 645.878 1047.45 610.905 C 1045.38 603.717 1038.58 587.153 1032.68 582.76 C 1002.68 560.463 977.158 644.761 970.437 662.918 C 960.823 688.794 951.496 714.774 942.456 740.855 C 879.9 918.582 813.393 1127.69 638.961 1225.97 C 584.063 1256.9 519.217 1280.7 455.841 1284.3 C 458.175 1199.73 453.565 1116.93 453.799 1032.52 C 454.276 974.557 455.176 916.601 456.499 858.653 C 457.321 827.472 458.997 796.131 459.094 764.965 C 459.201 731.018 457.449 696.838 456.988 662.91 C 456.866 638.928 457.207 614.947 458.012 590.978 C 458.752 563.529 459.85 538.339 463.795 511.144 C 478.022 413.067 551.282 383.696 641.297 378.426 z";

const PATH_BOTTOM =
  "M 977.31 956.129 C 997.917 955.777 1011.07 975.989 1017.31 993.549 C 1057.23 1105.88 1064.77 1230.15 1119.59 1337.33 C 1141.43 1380.05 1184.3 1416.62 1232.55 1388.29 C 1269.87 1364.7 1297.88 1320.87 1321.77 1284.28 C 1393.84 1173.95 1458.5 1088.51 1604.92 1130.76 C 1604.95 1147.55 1605.85 1165.26 1606.15 1182.24 C 1607.16 1248.26 1607.12 1314.3 1606.02 1380.32 C 1605.17 1457.22 1613.15 1555.96 1555.06 1614.98 C 1501.25 1669.65 1420.44 1670.69 1348.9 1671.3 C 1273.35 1671.35 1197.8 1670.15 1122.29 1667.71 C 1086.13 1666.78 1048.39 1664.97 1012.36 1665 L 775.44 1666.98 C 728.825 1667.6 682.256 1669.51 635.536 1668.14 C 581.685 1666.55 523.371 1655.07 485.122 1613.92 C 440.544 1565.96 443.303 1496.2 445.411 1435.14 C 660.47 1435.72 831.739 1319.32 902.14 1116.81 C 917.628 1072.26 931.986 1026.56 949.664 983.005 C 955.025 969.799 963.951 960.919 977.31 956.129 z";

let gradientCounter = 0;

function LogoMark(rawProps: LogoMarkProps) {
  const props = mergeProps({ size: 32, title: "Local Pulse" }, rawProps);
  const uid = `lp-${++gradientCounter}`;
  const fillId = `${uid}-fill`;
  const strokeId = `${uid}-stroke`;
  const domeId = `${uid}-dome`;
  return (
    <svg
      width={props.size}
      height={props.size}
      viewBox={VIEW_BOX}
      role="img"
      aria-label={props.title}
      class={props.class}
      xmlns="http://www.w3.org/2000/svg"
    >
      <title>{props.title}</title>
      <defs>
        <linearGradient
          id={fillId}
          gradientUnits="userSpaceOnUse"
          x1="1676"
          y1="378"
          x2="383"
          y2="1671"
        >
          <stop offset="0%" stop-color="#c95d2f" />
          <stop offset="55%" stop-color="#b2491f" />
          <stop offset="100%" stop-color="#923814" />
        </linearGradient>
        <linearGradient
          id={strokeId}
          gradientUnits="userSpaceOnUse"
          x1="1676"
          y1="378"
          x2="383"
          y2="1671"
        >
          <stop offset="0%" stop-color="#ffffff" stop-opacity="0.95" />
          <stop offset="35%" stop-color="#ffe5d0" stop-opacity="0.65" />
          <stop offset="65%" stop-color="#a04017" stop-opacity="0.5" />
          <stop offset="100%" stop-color="#5a2008" stop-opacity="0.65" />
        </linearGradient>
        <radialGradient
          id={domeId}
          cx="78%"
          cy="10%"
          r="58%"
          gradientUnits="objectBoundingBox"
        >
          <stop offset="0%" stop-color="#ffffff" stop-opacity="0.22" />
          <stop offset="55%" stop-color="#ffffff" stop-opacity="0" />
        </radialGradient>
      </defs>
      <g transform={SQUARE_TRANSFORM}>
        <path
          fill={`url(#${fillId})`}
          stroke={`url(#${strokeId})`}
          stroke-width="1.5"
          stroke-linejoin="round"
          d={PATH_TOP}
        />
        <path
          fill={`url(#${fillId})`}
          stroke={`url(#${strokeId})`}
          stroke-width="1.5"
          stroke-linejoin="round"
          d={PATH_BOTTOM}
        />
        <path fill={`url(#${domeId})`} d={PATH_TOP} />
      </g>
    </svg>
  );
}

export default LogoMark;
