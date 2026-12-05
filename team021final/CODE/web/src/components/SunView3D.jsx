import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Canvas, useThree } from '@react-three/fiber';
import { OrbitControls, Line } from '@react-three/drei';
import * as THREE from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';

// Axes: +x = east, +y = up, -z = north (+z = south)
// Scale: 1 scene unit = 5 meters for the buildings and the map. The panel, sun path and
// arrows are drawn bigger than real life so they stay easy to see among the buildings.
const METERS_PER_UNIT = 10;
const GROUND_SIZE = 300; // width of the ground in scene units (300 units = 1.5 km)
const LIGHT_DISTANCE = 200; // sunlight comes from far away so it can reach every building
const SHADOW_AREA = 60; // shadows are drawn this far from the panel (60 units = 300 m)
const SUN_DISTANCE = 8; // how far the sun path and sun ball are drawn from the panel
const SUN_SIZE = 1; // radius of the yellow sun ball
const CAMERA_TARGET = [0, 2, 0]; // where the camera looks at first (just above the panel)
const CENTER = [0, 0, 0]; // the panel's starting spot: on the ground at the city center
const PANEL_WIDTH = 2.0;
const PANEL_DEPTH = 1.2;
const PANEL_HEIGHT = 0.9; // height of the panel center above the ground
const DEMO_YEAR = 2025;

const toRad = (deg) => (deg * Math.PI) / 180;
const toDeg = (rad) => (rad * 180) / Math.PI;

// Approximate local standard time from longitude (Miami -80 -> UTC-5, Denver -105 -> UTC-7)
// Daylight saving time is ignored, so labels say "standard time"
function utcOffsetHours(lon) {
  return Math.round(lon / 15);
}

// Day of year (1-365) -> Date at the given local minutes after midnight
function makeDate(dayOfYear, minutes, lon) {
  const utcMs =
    Date.UTC(DEMO_YEAR, 0, dayOfYear, 0, 0) + (minutes - utcOffsetHours(lon) * 60) * 60 * 1000;
  return new Date(utcMs);
}

// Sun position (altitude, and azimuth measured from south, positive toward west), using the
// standard astronomical approximation from the SunCalc library (accurate to well under 1 degree)
function getSunPosition(date, lat, lon) {
  const rad = Math.PI / 180;
  const days = date.valueOf() / 86400000 - 0.5 + 2440588 - 2451545; // days since J2000
  const M = rad * (357.5291 + 0.98560028 * days); // solar mean anomaly
  const C = rad * (1.9148 * Math.sin(M) + 0.02 * Math.sin(2 * M) + 0.0003 * Math.sin(3 * M));
  const L = M + C + rad * 102.9372 + Math.PI; // ecliptic longitude
  const e = rad * 23.4397; // obliquity of the Earth
  const dec = Math.asin(Math.sin(e) * Math.sin(L));
  const ra = Math.atan2(Math.sin(L) * Math.cos(e), Math.cos(L));
  const phi = rad * lat;
  const H = rad * (280.16 + 360.9856235 * days) + rad * lon - ra; // hour angle
  return {
    azimuth: Math.atan2(Math.sin(H), Math.cos(H) * Math.sin(phi) - Math.tan(dec) * Math.cos(phi)),
    altitude: Math.asin(Math.sin(phi) * Math.sin(dec) + Math.cos(phi) * Math.cos(dec) * Math.cos(H)),
  };
}

// Unit vector pointing from the panel toward the sun, plus altitude in degrees
function sunVector(date, lat, lon) {
  const pos = getSunPosition(date, lat, lon);
  // SunCalc azimuth is measured from south, positive toward west. Convert to compass
  // azimuth (clockwise from north, 180 = south) to match the rest of SolarOPT
  const compassAz = pos.azimuth + Math.PI;
  const alt = pos.altitude;
  const v = new THREE.Vector3(
    Math.sin(compassAz) * Math.cos(alt), // east
    Math.sin(alt), // up
    -Math.cos(compassAz) * Math.cos(alt) // north is -z
  );
  return { vector: v, altitudeDeg: toDeg(alt), azimuthDeg: (toDeg(compassAz) + 360) % 360 };
}

// Unit vector perpendicular to the panel face, from SolarOPT's tilt/azimuth convention
function panelNormal(tiltDeg, azimuthDeg) {
  const t = toRad(tiltDeg);
  const a = toRad(azimuthDeg);
  return new THREE.Vector3(Math.sin(a) * Math.sin(t), Math.cos(t), -Math.cos(a) * Math.sin(t));
}

function formatTime(minutes) {
  const h = Math.floor(minutes / 60) % 24;
  const m = minutes % 60;
  const suffix = h < 12 ? 'am' : 'pm';
  const h12 = h % 12 === 0 ? 12 : h % 12;
  return `${h12}:${String(m).padStart(2, '0')} ${suffix}`;
}

function formatDay(dayOfYear) {
  const d = new Date(Date.UTC(DEMO_YEAR, 0, dayOfYear));
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', timeZone: 'UTC' });
}

function Panel({ tilt, azimuth }) {
  // Tilt about the x axis first (tips the face toward south), then turn about y to face
  // the requested azimuth. Euler order 'YXZ' applies X before Y
  const rotation = useMemo(
    () => new THREE.Euler(toRad(tilt), Math.PI - toRad(azimuth), 0, 'YXZ'),
    [tilt, azimuth]
  );
  return (
    <group position={[0, PANEL_HEIGHT, 0]} rotation={rotation}>
      {/* Panel body (dark frame) */}
      <mesh castShadow receiveShadow>
        <boxGeometry args={[PANEL_WIDTH, 0.05, PANEL_DEPTH]} />
        <meshStandardMaterial color="#1e293b" />
      </mesh>
      {/* Blue cell surface on the sun-facing side */}
      <mesh position={[0, 0.026, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <planeGeometry args={[PANEL_WIDTH * 0.94, PANEL_DEPTH * 0.9]} />
        <meshStandardMaterial color="#2563eb" metalness={0.3} roughness={0.35} />
      </mesh>
    </group>
  );
}

function Post() {
  return (
    <mesh position={[0, PANEL_HEIGHT / 2, 0]} castShadow>
      <cylinderGeometry args={[0.04, 0.04, PANEL_HEIGHT, 12]} />
      <meshStandardMaterial color="#64748b" />
    </mesh>
  );
}

function Arrow({ direction, color, length }) {
  const helper = useMemo(() => {
    const h = new THREE.ArrowHelper(
      direction.clone().normalize(),
      new THREE.Vector3(0, PANEL_HEIGHT, 0),
      length,
      color,
      0.25,
      0.14
    );
    return h;
  }, [direction, color, length]);
  return <primitive object={helper} />;
}

// Flat text label drawn onto a small canvas texture, so it stays inside the 3D scene
function makeLabelTexture(text) {
  const canvas = document.createElement('canvas');
  canvas.width = 64;
  canvas.height = 64;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = 'rgba(255,255,255,0.9)';
  ctx.beginPath();
  ctx.arc(32, 32, 28, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = '#334155';
  ctx.font = 'bold 34px sans-serif';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(text, 32, 34);
  return new THREE.CanvasTexture(canvas);
}

function CompassLabels() {
  const r = 5.6;
  const labels = useMemo(
    () => [
      ['N', [0, 0.35, -r]],
      ['S', [0, 0.35, r]],
      ['E', [r, 0.35, 0]],
      ['W', [-r, 0.35, 0]],
    ].map(([text, pos]) => ({ text, pos, texture: makeLabelTexture(text) })),
    []
  );
  return labels.map(({ text, pos, texture }) => (
    <sprite key={text} position={pos} scale={[0.85, 0.85, 1]}>
      <spriteMaterial map={texture} depthTest={false} />
    </sprite>
  ));
}

// Is the point (x, z) inside the building's outline? (standard "ray casting" check:
// draw a line from the point to the right and count how many edges it crosses)
function isInside(x, z, footprint) {
  let inside = false;
  for (let i = 0, j = footprint.length - 1; i < footprint.length; j = i++) {
    const [x1, z1] = footprint[i];
    const [x2, z2] = footprint[j];
    const crosses = z1 > z !== z2 > z && x < ((x2 - x1) * (z - z1)) / (z2 - z1) + x1;
    if (crosses) inside = !inside;
  }
  return inside;
}

// Turn the buildings from fetch_buildings.py into one 3D shape
function makeBuildingsGeometry(buildings) {
  const blocks = [];

  for (const building of buildings) {
    // Meters -> scene units
    const footprint = building.footprint.map(([x, z]) => [x / METERS_PER_UNIT, z / METERS_PER_UNIT]);
    const height = building.height / METERS_PER_UNIT;

    // Skip a building that the panel would be standing inside
    if (isInside(0, 0, footprint)) continue;

    // Draw the outline flat, then push it up into a block. three.js draws shapes on the
    // x/y plane and extrudes them along z, so we draw (x, -z) and then tip the block
    // over (rotateX) so it stands up along y with north still pointing to -z.
    const shape = new THREE.Shape(footprint.map(([x, z]) => new THREE.Vector2(x, -z)));
    const block = new THREE.ExtrudeGeometry(shape, { depth: height, bevelEnabled: false });
    block.rotateX(-Math.PI / 2);
    blocks.push(block);
  }

  if (blocks.length === 0) return null;

  // Combining every building into one shape is much faster to draw than hundreds of shapes
  const merged = mergeGeometries(blocks);
  blocks.forEach((block) => block.dispose());
  return merged;
}

// Clicking a roof puts the panel on top of that building. Clicking a wall does nothing.
function handleBuildingClick(event, onMovePanel) {
  event.stopPropagation(); // don't also move the panel to the ground behind the building
  if (event.delta > 5) return; // the mouse moved, so this was a drag to rotate, not a click

  // The "normal" points straight out of the surface that was clicked.
  // On a roof it points up (y close to 1), on a wall it points sideways (y close to 0).
  const clickedRoof = event.face && event.face.normal.y > 0.9;
  if (clickedRoof) onMovePanel([event.point.x, event.point.y, event.point.z]);
}

function Buildings({ buildings, onMovePanel }) {
  const geometry = useMemo(() => makeBuildingsGeometry(buildings), [buildings]);

  // Free the old shape's memory when the city changes
  useEffect(() => () => geometry?.dispose(), [geometry]);

  if (!geometry) return null;
  return (
    <mesh geometry={geometry} castShadow receiveShadow onClick={(event) => handleBuildingClick(event, onMovePanel)}>
      <meshStandardMaterial color="#e2e8f0" roughness={0.9} />
    </mesh>
  );
}

// Load web/public/data/buildings/<locationId>.json (made by pipeline/fetch_buildings.py).
// Returns an empty list if the city has no buildings file.
function useBuildings(locationId) {
  // Remember which city the loaded buildings belong to, so we never show the old city's
  // buildings while the new city's file is still loading
  const [loaded, setLoaded] = useState({ locationId: null, buildings: [] });

  useEffect(() => {
    let cancelled = false; // ignore the answer if the user switched cities in the meantime

    fetch(`${import.meta.env.BASE_URL}data/buildings/${locationId}.json`)
      .then((response) => (response.ok ? response.json() : { buildings: [] }))
      .catch(() => ({ buildings: [] }))
      .then((data) => {
        if (!cancelled) setLoaded({ locationId, buildings: data.buildings || [] });
      });

    return () => {
      cancelled = true;
    };
  }, [locationId]);

  return loaded.locationId === locationId ? loaded.buildings : [];
}

function Scene({ lat, lon, tilt, azimuth, dayOfYear, minutes, buildings, panelSpot, onMovePanel }) {
  const sun = useMemo(
    () => sunVector(makeDate(dayOfYear, minutes, lon), lat, lon),
    [lat, lon, dayOfYear, minutes]
  );
  const normal = useMemo(() => panelNormal(tilt, azimuth), [tilt, azimuth]);

  // Sun's arc across the sky for the selected day (daytime points only)
  const pathPoints = useMemo(() => {
    const points = [];
    for (let m = 0; m <= 24 * 60; m += 10) {
      const s = sunVector(makeDate(dayOfYear, m, lon), lat, lon);
      if (s.altitudeDeg > -1) {
        points.push(s.vector.clone().multiplyScalar(SUN_DISTANCE).add(new THREE.Vector3(0, PANEL_HEIGHT, 0)));
      }
    }
    return points;
  }, [lat, lon, dayOfYear]);

  const sunUp = sun.altitudeDeg > 0;
  const sunPosition = sun.vector.clone().multiplyScalar(SUN_DISTANCE).add(new THREE.Vector3(0, PANEL_HEIGHT, 0));
  // The light that makes the shadows sits far away in the sun's direction (above the
  // buildings). The yellow sun ball stays close to the panel so it's easy to see.
  // The shadow light aims at wherever the panel is, so shadows stay sharp around it.
  const [panelX, panelY, panelZ] = panelSpot; // panelY is above 0 when it's on a roof
  const lightTarget = useMemo(() => new THREE.Object3D(), []);
  const lightPosition = sun.vector
    .clone()
    .multiplyScalar(LIGHT_DISTANCE)
    .add(new THREE.Vector3(panelX, panelY, panelZ));

  // Click on the ground to move the panel there
  function handleGroundClick(event) {
    if (event.delta > 5) return; // the mouse moved, so this was a drag to rotate, not a click
    onMovePanel([event.point.x, 0, event.point.z]);
  }

  const skyColor = sunUp ? '#e0f2fe' : '#1e293b';

  return (
    <>
      <color attach="background" args={[skyColor]} />
      {/* Fog fades the far-away ground into the sky so you don't see where the map ends */}
      <fog attach="fog" args={[skyColor, 80, GROUND_SIZE / 2]} />
      <ambientLight intensity={sunUp ? 0.45 : 0.15} />
      <hemisphereLight args={['#ffffff', '#94a3b8', sunUp ? 0.35 : 0.05]} />
      {sunUp && (
        <directionalLight
          position={lightPosition.toArray()}
          target={lightTarget}
          intensity={2.2}
          castShadow
          shadow-mapSize-width={4096}
          shadow-mapSize-height={4096}
          shadow-camera-left={-SHADOW_AREA}
          shadow-camera-right={SHADOW_AREA}
          shadow-camera-top={SHADOW_AREA}
          shadow-camera-bottom={-SHADOW_AREA}
          shadow-camera-near={1}
          shadow-camera-far={LIGHT_DISTANCE * 2}
          shadow-bias={-0.0005}
          shadow-normalBias={0.05}
        />
      )}

      <primitive object={lightTarget} position={[panelX, panelY, panelZ]} />

      {/* Ground */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} receiveShadow onClick={handleGroundClick}>
        <planeGeometry args={[GROUND_SIZE, GROUND_SIZE]} />
        <meshStandardMaterial color="#d9e3d0" />
      </mesh>
      <Buildings buildings={buildings} onMovePanel={onMovePanel} />

      {/* Everything in this group moves together when the panel is moved */}
      <group position={[panelX, panelY, panelZ]}>
        <CompassLabels />
        <Post />
        <Panel tilt={tilt} azimuth={azimuth} />

        {/* Sun path and sun */}
        {pathPoints.length > 1 && (
          <Line points={pathPoints} color="#f59e0b" lineWidth={2} dashed dashSize={0.8} gapSize={0.5} />
        )}
        {sunUp && (
          <mesh position={sunPosition.toArray()}>
            <sphereGeometry args={[SUN_SIZE, 32, 32]} />
            <meshBasicMaterial color="#fbbf24" />
          </mesh>
        )}

        {/* Panel normal (purple) and direction to the sun (orange) */}
        <Arrow direction={normal} color="#7c3aed" length={1.8} />
        {sunUp && <Arrow direction={sun.vector} color="#d97706" length={2.6} />}
      </group>
    </>
  );
}

// When the panel moves, slide the camera along with it so the view stays the same,
// just centered on the panel's new spot
function FollowPanel({ panelSpot }) {
  const getScene = useThree((state) => state.get);
  const lastSpot = useRef(panelSpot);

  useEffect(() => {
    const { camera, controls } = getScene(); // controls = the OrbitControls below
    if (!controls) return;
    const [x, y, z] = panelSpot;
    const [lastX, lastY, lastZ] = lastSpot.current;
    camera.position.x += x - lastX;
    camera.position.y += y - lastY;
    camera.position.z += z - lastZ;
    controls.target.set(x, y + 2, z);
    controls.update();
    lastSpot.current = panelSpot;
  }, [getScene, panelSpot]);

  return null;
}

/**
 * 3D sunlight view: a panel at the selected tilt/azimuth, the sun's path for the chosen
 * day, the sun at the chosen time, shadows, and the incidence angle between the panel's
 * facing direction and the sun. Sun position is computed from lat/lon/time only
 * (not including clouds or weather)
 */
export function SunView3D({ locationId, locationName, latitude, longitude, tilt, azimuth }) {
  const buildings = useBuildings(locationId);
  const [dayOfYear, setDayOfYear] = useState(172); // ~June 21
  const [minutes, setMinutes] = useState(11 * 60);
  const [playing, setPlaying] = useState(false);

  // Where the panel stands, in scene units from the city center: [x, height, z].
  // The height is 0 on the ground, or the building's height when it's on a roof.
  // Remember the city too, so the panel goes back to the center when you switch cities.
  const [moved, setMoved] = useState({ locationId, spot: CENTER });
  const panelSpot = moved.locationId === locationId ? moved.spot : CENTER;
  const movePanel = (spot) => setMoved({ locationId, spot });
  const isMoved = panelSpot !== CENTER;

  // Describe the panel's spot in meters, e.g. "120 m east, 45 m north of the center"
  const metersEast = Math.round(panelSpot[0] * METERS_PER_UNIT);
  const metersUp = Math.round(panelSpot[1] * METERS_PER_UNIT);
  const metersNorth = Math.round(-panelSpot[2] * METERS_PER_UNIT);
  let spotLabel = `${Math.abs(metersEast)} m ${metersEast >= 0 ? 'east' : 'west'}, ${Math.abs(metersNorth)} m ${metersNorth >= 0 ? 'north' : 'south'} of the center`;
  if (metersUp > 0) spotLabel += `, on a roof ${metersUp} m up`;

  // Play button: advance the clock 10 minutes every 80 ms, wrapping at midnight.
  useEffect(() => {
    if (!playing) return undefined;
    const id = setInterval(() => setMinutes((m) => (m + 10) % (24 * 60)), 80);
    return () => clearInterval(id);
  }, [playing]);

  const sun = useMemo(
    () => sunVector(makeDate(dayOfYear, minutes, longitude), latitude, longitude),
    [latitude, longitude, dayOfYear, minutes]
  );
  const normal = useMemo(() => panelNormal(tilt, azimuth), [tilt, azimuth]);

  const sunUp = sun.altitudeDeg > 0;
  const cosIncidence = normal.dot(sun.vector);
  const incidenceDeg = toDeg(Math.acos(Math.min(1, Math.max(-1, cosIncidence))));
  // Share of full-strength direct sunlight the panel catches (cosine of the incidence angle)
  const directShare = sunUp ? Math.max(0, cosIncidence) : 0;

  let status;
  if (!sunUp) status = 'Sun is below the horizon';
  else if (cosIncidence <= 0) status = 'Sun is behind the panel (no direct light)';
  else status = `Panel catches ${Math.round(directShare * 100)}% of full-strength direct sun`;

  const latLabel = `${Math.abs(latitude).toFixed(2)}° ${latitude >= 0 ? 'N' : 'S'}`;
  const lonLabel = `${Math.abs(longitude).toFixed(2)}° ${longitude >= 0 ? 'E' : 'W'}`;

  return (
    <div className="dashboard-card sun-view-card">
      <div className="card-header-compact">
        <div>
          <h3 className="card-title-main">3D Sunlight View</h3>
          <p className="card-subtitle-main">
            {locationName} ({latLabel}, {lonLabel}) · panel at {tilt}° tilt facing {azimuth}° · drag to rotate, scroll to zoom, click the ground or a roof to move the panel
          </p>
        </div>
      </div>

      <div style={{ height: 380, borderRadius: 8, overflow: 'hidden', border: '1px solid #e2e8f0' }}>
        <Canvas shadows camera={{ position: [20, 14, 25], fov: 45, far: 1000 }}>
          <Scene
            lat={latitude}
            lon={longitude}
            tilt={tilt}
            azimuth={azimuth}
            dayOfYear={dayOfYear}
            minutes={minutes}
            buildings={buildings}
            panelSpot={panelSpot}
            onMovePanel={movePanel}
          />
          <FollowPanel panelSpot={panelSpot} />
          <OrbitControls makeDefault target={CAMERA_TARGET} maxPolarAngle={Math.PI / 2 - 0.05} minDistance={4} maxDistance={90} />
        </Canvas>
      </div>

      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 16, marginTop: 12, alignItems: 'center' }}>
        <label style={{ display: 'flex', alignItems: 'center', gap: 8, flex: '1 1 220px' }}>
          <span style={{ minWidth: 34 }}>Date</span>
          <input
            type="range"
            min={1}
            max={365}
            step={1}
            value={dayOfYear}
            onChange={(e) => setDayOfYear(Number(e.target.value))}
            style={{ flex: 1 }}
          />
          <span style={{ minWidth: 52, fontWeight: 600 }}>{formatDay(dayOfYear)}</span>
        </label>
        <label style={{ display: 'flex', alignItems: 'center', gap: 8, flex: '1 1 220px' }}>
          <span style={{ minWidth: 34 }}>Time</span>
          <input
            type="range"
            min={0}
            max={24 * 60 - 10}
            step={10}
            value={minutes}
            onChange={(e) => setMinutes(Number(e.target.value))}
            style={{ flex: 1 }}
          />
          <span style={{ minWidth: 64, fontWeight: 600 }}>{formatTime(minutes)}</span>
        </label>
        <button type="button" className="preset-btn" onClick={() => setPlaying((p) => !p)}>
          {playing ? 'Pause' : 'Play day'}
        </button>
        <button
          type="button"
          className="preset-btn"
          onClick={() => movePanel(CENTER)}
          disabled={!isMoved}
        >
          Reset panel spot
        </button>
      </div>

      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 20, marginTop: 10, fontSize: 13, color: '#475569' }}>
        <span>
          Sun height: <strong>{sunUp ? `${Math.round(sun.altitudeDeg)}°` : 'below horizon'}</strong>
        </span>
        <span>
          Incidence angle: <strong>{sunUp ? `${Math.round(incidenceDeg)}°` : '—'}</strong>
        </span>
        <span>{status}</span>
        {isMoved && <span>Panel: {spotLabel}</span>}
      </div>
      <p style={{ fontSize: 12, color: '#64748b', margin: '8px 0 0' }}>
        Purple arrow: direction the panel faces. Orange arrow: direction to the sun. A smaller angle
        between them means more direct sunlight. Times are local standard time; clouds are not shown.
      </p>
      {buildings.length > 0 && (
        <p style={{ fontSize: 12, color: '#64748b', margin: '4px 0 0' }}>
          Buildings are shown for context only and are not part of the energy estimate. The panel
          is drawn larger than real size. Building data © OpenStreetMap contributors.
        </p>
      )}
    </div>
  );
}