import React, { useState, useMemo } from 'react';
import { LOCATIONS, DEFAULT_LOCATION_ID } from './data/locations';
import { useSolarData } from './hooks/useSolarData';
import {
  selectOptimalConfiguration,
  findConfiguration,
  recalculateBaselines,
} from './utils/optimization';

import { Header } from './components/Header';
import { LocationSelector } from './components/LocationSelector';
import { LocationMap } from './components/LocationMap';
import { RiskSlider } from './components/RiskSlider';
import { SummaryCards } from './components/SummaryCards';
import { SolarHeatmap } from './components/SolarHeatmap';
import { YearlyEnergyChart } from './components/YearlyEnergyChart';
import { BaselineComparison } from './components/BaselineComparison';
import { ConfigurationDetail } from './components/ConfigurationDetail';
import { SunView3D } from './components/SunView3D';

import './styles/dashboard.css';

export default function App() {
  const [selectedLocationId, setSelectedLocationId] = useState(DEFAULT_LOCATION_ID);
  const [lambdaValue, setLambdaValue] = useState(0.5);
  const [manualSelection, setManualSelection] = useState(null);

  // Active location metadata from registry
  const activeLocation = useMemo(
    () => LOCATIONS.find((loc) => loc.id === selectedLocationId) || LOCATIONS[0],
    [selectedLocationId]
  );

  // Fetch precomputed data bundle from Vite public directory
  const { data, loading, error, retry } = useSolarData(activeLocation.file);

  // Reset manual configuration inspection when switching locations
  const handleLocationChange = (newLocationId) => {
    setSelectedLocationId(newLocationId);
    setManualSelection(null);
  };

  // Compute optimal configuration based on current lambda using training statistics only
  const optimalConfig = useMemo(() => {
    if (!data || !data.configurations) return null;
    return selectOptimalConfiguration(data.configurations, lambdaValue);
  }, [data, lambdaValue]);

  // Determine currently selected configuration (either manually inspected cell or optimal)
  const selectedConfig = useMemo(() => {
    if (!data || !data.configurations) return null;
    if (manualSelection) {
      const found = findConfiguration(
        data.configurations,
        manualSelection.tilt,
        manualSelection.azimuth
      );
      if (found) return found;
    }
    return optimalConfig;
  }, [data, manualSelection, optimalConfig]);

  // Recalculate baseline comparisons for the active lambda
  const baselinesData = useMemo(() => {
    if (!data) return null;
    return recalculateBaselines(data, lambdaValue);
  }, [data, lambdaValue]);

  // Reset manual exploration back to the optimal configuration
  const handleResetToOptimal = () => {
    setManualSelection(null);
  };

  // Handle cell selection from the heatmap
  const handleSelectHeatmapCell = ({ tilt, azimuth }) => {
    setManualSelection({ tilt, azimuth });
  };

  const hasValidData =
    !loading &&
    !error &&
    data &&
    Array.isArray(data.configurations) &&
    data.configurations.length > 0;

  return (
    <div className="dashboard-root">
      <Header />

      <main className="dashboard-main-container">
        {/* Left Sidebar remains mounted so location switching and map transitions stay smooth */}
        <aside className="dashboard-sidebar">
          <LocationSelector
            selectedLocationId={selectedLocationId}
            onSelectLocation={handleLocationChange}
          />

          <LocationMap
            selectedLocationId={selectedLocationId}
            onSelectLocation={handleLocationChange}
          />

          <RiskSlider
            lambdaValue={lambdaValue}
            onChangeLambda={setLambdaValue}
            isMultiYear={activeLocation.isMultiYear}
          />
        </aside>

        {/* Main Analytics Content */}
        <section className="dashboard-content">
          {loading && (
            <div className="dashboard-card dashboard-state-card" role="status" aria-live="polite">
              <div className="solar-spinner" aria-hidden="true"></div>
              <h3 className="state-card-title">Loading {activeLocation.name} Solar Data...</h3>
              <p className="state-card-text">
                Retrieving precomputed NREL NSRDB weather and pvlib energy estimates across 361 orientations.
              </p>
            </div>
          )}

          {!loading && error && (
            <div className="dashboard-card dashboard-error-state" role="alert">
              <div className="error-icon-wrap" aria-hidden="true">!</div>
              <h3 className="error-title">Unable to Load {activeLocation.name} Dataset</h3>
              <p className="error-message-text">{error}</p>
              <p className="error-guidance-text">
                Retry fetching the dataset or select another site from the sidebar.
              </p>
              <div className="state-actions-row">
                <button
                  type="button"
                  className="retry-load-btn"
                  onClick={retry}
                  disabled={loading}
                >
                  Retry Loading
                </button>
              </div>
            </div>
          )}

          {!loading && !error && !hasValidData && (
            <div className="dashboard-card dashboard-state-card empty-state-panel">
              <h3 className="state-card-title">No Solar Configuration Data Available</h3>
              <p className="state-card-text">
                No valid panel configurations were found for {activeLocation.name}. Try reloading or selecting another site.
              </p>
              <div className="state-actions-row">
                <button
                  type="button"
                  className="retry-load-btn"
                  onClick={retry}
                >
                  Reload Dataset
                </button>
              </div>
            </div>
          )}

          {hasValidData && (
            <>
              {/* Top Metric Cards */}
              <SummaryCards
                optimalConfig={optimalConfig}
                selectedConfig={selectedConfig}
                lambdaValue={lambdaValue}
                isMultiYear={activeLocation.isMultiYear}
                onResetToOptimal={handleResetToOptimal}
              />

              {/* Interactive Energy Optimization Heatmap */}
              <SolarHeatmap
                configurations={data.configurations}
                optimalConfig={optimalConfig}
                selectedConfig={selectedConfig}
                lambdaValue={lambdaValue}
                isMultiYear={activeLocation.isMultiYear}
                onSelectConfig={handleSelectHeatmapCell}
              />

              {/* 3D Sunlight View, linked to the selected heatmap configuration */}
              {selectedConfig && (
                <SunView3D
                  locationId={activeLocation.id}
                  locationName={activeLocation.name}
                  latitude={activeLocation.coordinates[0]}
                  longitude={activeLocation.coordinates[1]}
                  tilt={selectedConfig.tilt}
                  azimuth={selectedConfig.azimuth}
                />
              )}

              {/* Dual Chart Row: Yearly Series & Baseline Benchmarks */}
              <div className="dual-chart-row">
                <YearlyEnergyChart
                  selectedConfig={selectedConfig}
                  trainYears={data.recommendation?.train_years}
                  heldOutYears={data.recommendation?.held_out_years}
                  isMultiYear={activeLocation.isMultiYear}
                />

                <BaselineComparison
                  baselinesData={baselinesData}
                  lambdaValue={lambdaValue}
                  isMultiYear={activeLocation.isMultiYear}
                />
              </div>

              {/* System Configuration & Provenance */}
              <ConfigurationDetail
                metadata={data.metadata}
                schemaVersion={data.schema_version}
              />
            </>
          )}
        </section>
      </main>
    </div>
  );
}