import pandas as pd
import numpy as np
import torch
import torch.nn as nn
import json
import os
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

class MultiTargetLCAModel(nn.Module):
    
    def __init__(self, input_dim, shared_dims, specialist_dims, output_dim, dropout=0.3):
        super(MultiTargetLCAModel, self).__init__()
        
        self.shared_layers = nn.ModuleList()
        prev_dim = input_dim
        
        for dim in shared_dims:
            self.shared_layers.extend([
                nn.Linear(prev_dim, dim),
                nn.ReLU(),
                nn.BatchNorm1d(dim),
                nn.Dropout(dropout)
            ])
            prev_dim = dim
        
        self.shared_network = nn.Sequential(*self.shared_layers)
        
        # Primary emissions head (CO2)
        self.primary_head = nn.Sequential(
            nn.Linear(prev_dim, specialist_dims[0]),
            nn.ReLU(),
            nn.Dropout(dropout/2),
            nn.Linear(specialist_dims[0], 1)
        )
        
        # Trace emissions head (CH4, N2O)
        self.trace_head = nn.Sequential(
            nn.Linear(prev_dim, specialist_dims[1]),
            nn.ReLU(),
            nn.BatchNorm1d(specialist_dims[1]),
            nn.Dropout(dropout),
            nn.Linear(specialist_dims[1], specialist_dims[1]//2),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(specialist_dims[1]//2, 2)
        )
        
        # Air pollutants head (SO2, NOx, PM2.5)
        self.air_pollutants_head = nn.Sequential(
            nn.Linear(prev_dim, specialist_dims[2]),
            nn.ReLU(),
            nn.BatchNorm1d(specialist_dims[2]),
            nn.Dropout(dropout),
            nn.Linear(specialist_dims[2], specialist_dims[2]//2),
            nn.ReLU(),
            nn.Dropout(dropout/2),
            nn.Linear(specialist_dims[2]//2, 3)
        )
        
        # Water discharge head
        self.water_head = nn.Sequential(
            nn.Linear(prev_dim, specialist_dims[3]),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(specialist_dims[3], 1)
        )
        
        # Attention mechanism
        self.attention = nn.Sequential(
            nn.Linear(prev_dim, prev_dim//4),
            nn.Tanh(),
            nn.Linear(prev_dim//4, prev_dim),
            nn.Softmax(dim=1)
        )
        
    def forward(self, x):
        # Shared feature extraction
        shared_features = self.shared_network(x)
        
        # Apply attention
        attention_weights = self.attention(shared_features)
        attended_features = shared_features * attention_weights
        
        # Specialist predictions
        primary_out = self.primary_head(attended_features)
        trace_out = self.trace_head(attended_features)
        air_out = self.air_pollutants_head(attended_features)
        water_out = self.water_head(attended_features)
        
        # Combine outputs
        output = torch.cat([primary_out, trace_out, air_out, water_out], dim=1)
        return output

class InteractiveLCADemo:
    def predict_missing_values(self, partial_inputs):
        """Predict missing input values based on available inputs and training data patterns"""
        if self.model_data is None:
            print("❌ Model data not available for missing value prediction!")
            return partial_inputs
        
        # Get the training data statistics for intelligent defaults
        feature_columns = self.model_data['feature_columns']
        
        # Define input dependencies and correlations
        correlations = {
            'Mining_Electricity_kWh_per_t_ore': {
                'open_pit': 45, 'underground': 80, 'mixed': 62
            },
            'Mining_Diesel_L_per_t_ore': {
                'open_pit': 10, 'underground': 15, 'mixed': 12
            },
            'Concentration_Electricity_kWh_per_t_ore': {
                'flotation': 30, 'heap_leach': 15, 'sx_ew': 40
            },
            'Smelting_Energy_Intensity_MJ_per_t_concentrate': {
                'coal': 3800, 'heavy_fuel_oil': 3400, 'natural_gas': 3200, 'electricity': 3000, 'mixed_fuels': 3500
            },
            'Smelting_Electricity_kWh_per_t': {
                'coal': 180, 'heavy_fuel_oil': 200, 'natural_gas': 220, 'electricity': 250, 'mixed_fuels': 200
            }
        }
        
        # Regional adjustments
        regional_adjustments = {
            'odisha_kendujhar': {'energy_factor': 0.95, 'water_factor': 1.1},
            'jharkhand_singhbhum': {'energy_factor': 1.0, 'water_factor': 1.0},
            'rajasthan_khetri': {'energy_factor': 1.1, 'water_factor': 0.8},
            'karnataka_chitradurga': {'energy_factor': 0.9, 'water_factor': 0.9},
            'chhattisgarh_bastar': {'energy_factor': 0.95, 'water_factor': 1.05},
            'madhya_pradesh_malanjkhand': {'energy_factor': 1.0, 'water_factor': 0.95}
        }
        
        predicted_inputs = partial_inputs.copy()
        
        # Get regional adjustment factor
        region = predicted_inputs.get('Geographic_Region', 'jharkhand_singhbhum')
        energy_factor = regional_adjustments.get(region, {}).get('energy_factor', 1.0)
        water_factor = regional_adjustments.get(region, {}).get('water_factor', 1.0)
        
        # Predict missing values based on correlations
        if 'Mining_Electricity_kWh_per_t_ore' not in predicted_inputs:
            mining_method = predicted_inputs.get('Mining_Method', 'open_pit')
            base_value = correlations['Mining_Electricity_kWh_per_t_ore'].get(mining_method, 60)
            predicted_inputs['Mining_Electricity_kWh_per_t_ore'] = base_value * energy_factor
        
        if 'Mining_Diesel_L_per_t_ore' not in predicted_inputs:
            mining_method = predicted_inputs.get('Mining_Method', 'open_pit')
            base_value = correlations['Mining_Diesel_L_per_t_ore'].get(mining_method, 12)
            predicted_inputs['Mining_Diesel_L_per_t_ore'] = base_value * energy_factor
        
        if 'Concentration_Electricity_kWh_per_t_ore' not in predicted_inputs:
            process_route = predicted_inputs.get('Concentration_Process_Route', 'flotation')
            base_value = correlations['Concentration_Electricity_kWh_per_t_ore'].get(process_route, 30)
            predicted_inputs['Concentration_Electricity_kWh_per_t_ore'] = base_value * energy_factor
        
        if 'Smelting_Energy_Intensity_MJ_per_t_concentrate' not in predicted_inputs:
            fuel_type = predicted_inputs.get('Smelting_Fuel_Type', 'coal')
            base_value = correlations['Smelting_Energy_Intensity_MJ_per_t_concentrate'].get(fuel_type, 3500)
            predicted_inputs['Smelting_Energy_Intensity_MJ_per_t_concentrate'] = base_value * energy_factor
        
        if 'Smelting_Electricity_kWh_per_t' not in predicted_inputs:
            fuel_type = predicted_inputs.get('Smelting_Fuel_Type', 'coal')
            base_value = correlations['Smelting_Electricity_kWh_per_t'].get(fuel_type, 200)
            predicted_inputs['Smelting_Electricity_kWh_per_t'] = base_value * energy_factor
        
        if 'Water_Recycling_Rate_percent' not in predicted_inputs:
            # Higher recycling rates in water-scarce regions
            base_recycling = 75 if region in ['rajasthan_khetri'] else 80
            predicted_inputs['Water_Recycling_Rate_percent'] = base_recycling * water_factor
        
        # Ore grade dependent predictions
        ore_grade = predicted_inputs.get('Ore_Grade_percent', 1.5)
        if 'Stripping_Ratio_t_waste_per_t_ore' not in predicted_inputs:
            # Lower grade ores typically have higher stripping ratios
            predicted_inputs['Stripping_Ratio_t_waste_per_t_ore'] = max(1.5, 4.0 - ore_grade)
        
        if 'Concentration_Recovery_Rate_percent' not in predicted_inputs:
            # Higher grade ores typically have better recovery rates
            predicted_inputs['Concentration_Recovery_Rate_percent'] = min(95, 85 + ore_grade * 3)
        
        # System boundary dependent predictions - Transport included for all stages
        system_boundary = predicted_inputs.get('System_Boundary', 'cradle_to_gate')
        
        # Calculate comprehensive transport distances for different stages
        # Stage 1: Mine to Concentration Plant (always included except gate_to_gate)
        # Stage 2: Concentration Plant to Smelter (always included except gate_to_gate)  
        # Stage 3: Smelter to Refinery (always included except gate_to_gate)
        # Stage 4: Refinery to Manufacturing Plant (always included except gate_to_gate)
        # Stage 5: Manufacturing Plant to Customer (cradle_to_grave, cradle_to_cradle only)
        # Stage 6: Customer to Recycling/Disposal (cradle_to_grave, cradle_to_cradle only)
        
        if system_boundary == 'gate_to_gate':
            # Gate-to-gate only covers manufacturing processes, no transport
            predicted_inputs['Transport_Distance_km'] = 0
            predicted_inputs['Transport_Load_Factor_percent'] = 0
            predicted_inputs['Transport_Mode'] = 'not_applicable'
            predicted_inputs['Transport_Fuel_Type'] = 'not_applicable'
        else:
            # All other boundaries include comprehensive transport
            if 'Transport_Distance_km' not in predicted_inputs:
                # Calculate total transport distance for all applicable stages
                base_distances = {
                    'mine_to_concentration': 50,    # Mine to concentration plant
                    'concentration_to_smelter': 150, # Concentration plant to smelter
                    'smelter_to_refinery': 200,     # Smelter to refinery  
                    'refinery_to_manufacturing': 300, # Refinery to manufacturing plant
                    'manufacturing_to_customer': 500, # Manufacturing to customer
                    'customer_to_disposal': 100      # Customer to disposal/recycling
                }
                
                if system_boundary == 'cradle_to_gate':
                    # Mine → Concentration → Smelter → Refinery → Manufacturing Plant
                    total_distance = (base_distances['mine_to_concentration'] + 
                                    base_distances['concentration_to_smelter'] +
                                    base_distances['smelter_to_refinery'] +
                                    base_distances['refinery_to_manufacturing'])
                    predicted_inputs['Transport_Distance_km'] = total_distance  # ~700 km
                    
                elif system_boundary == 'cradle_to_grave':
                    # All stages including customer delivery and disposal
                    total_distance = sum(base_distances.values())
                    predicted_inputs['Transport_Distance_km'] = total_distance  # ~1300 km
                    
                elif system_boundary == 'cradle_to_cradle':
                    # All stages including recycling (slightly longer for collection network)
                    total_distance = sum(base_distances.values()) + 50  # Extra for recycling network
                    predicted_inputs['Transport_Distance_km'] = total_distance  # ~1350 km
                    
            if 'Transport_Load_Factor_percent' not in predicted_inputs:
                # Different load factors for different transport stages
                if system_boundary == 'cradle_to_gate':
                    predicted_inputs['Transport_Load_Factor_percent'] = 90  # High efficiency for industrial transport
                else:
                    predicted_inputs['Transport_Load_Factor_percent'] = 80  # Lower for customer delivery
                    
            if 'Transport_Mode' not in predicted_inputs:
                # Mixed transport mode for comprehensive coverage
                predicted_inputs['Transport_Mode'] = 'multimodal_optimized'
                
            if 'Transport_Fuel_Type' not in predicted_inputs:
                # Optimized fuel mix for different stages
                predicted_inputs['Transport_Fuel_Type'] = 'mixed_optimized'
        
        # Default values for remaining missing parameters
        defaults = {
            'Copper_Quantity_tonnes': 1000,
            'System_Boundary': 'cradle_to_gate',
            'Geographic_Region': 'jharkhand_singhbhum',
            'Ore_Grade_percent': 1.5,
            'Mining_Method': 'open_pit',
            'Mining_Explosives_kg_per_t_ore': 1.2,
            'Concentration_Process_Route': 'flotation',
            'Concentration_Reagent_kg_per_t_ore': 2.5,
            'Smelting_Fuel_Type': 'coal',
            'Smelting_SO2_Capture_Efficiency_percent': 95,
            'Refining_Electricity_kWh_per_t_Cu': 2000,
            'Refining_Renewable_Electricity_percent': 20,
            'Refining_Scrap_Input_percent': 15,
            'Manufacturing_Product_Type': 'copper_wire',
            'Manufacturing_Energy_kWh_per_t_product': 1000,
            'Manufacturing_Packaging_Type': 'bulk_no_packaging',
            'Recycling_Collection_Rate_percent': 85,
            'Recycling_Efficiency_percent': 95
        }
        
        # Fill in any remaining missing values with defaults
        for key, default_value in defaults.items():
            if key not in predicted_inputs:
                predicted_inputs[key] = default_value
        
        return predicted_inputs

    def run_with_inputs(self, user_inputs: dict):
        """Run the LCA prediction using provided user_inputs dict, return results as JSON."""
        if self.model is None:
            raise RuntimeError("Model not loaded!")

        # Predict missing values based on available inputs
        self.user_inputs = self.predict_missing_values(user_inputs)
        
        # Fill in any dependent fields (e.g., recycling uses refining scrap input)
        if 'Refining_Scrap_Input_percent' in self.user_inputs:
            self.user_inputs['Recycling_Scrap_Input_percent'] = self.user_inputs['Refining_Scrap_Input_percent']

        self.predict_environmental_impacts()
        
        # Calculate additional analysis results
        copper_qty = self.user_inputs['Copper_Quantity_tonnes']
        
        # Environmental outputs with units and explanations
        impact_info = {
            'Direct_CO2_kg_per_t_Cu': ('CO₂ Emissions', 'kg CO₂/tonne Cu', 'Primary greenhouse gas'),
            'CH4_kg_per_t_Cu': ('CH₄ Emissions', 'kg CH₄/tonne Cu', 'Methane (potent greenhouse gas)'),
            'N2O_kg_per_t_Cu': ('N₂O Emissions', 'kg N₂O/tonne Cu', 'Nitrous oxide (greenhouse gas)'),
            'SO2_kg_per_t_Cu': ('SO₂ Emissions', 'kg SO₂/tonne Cu', 'Sulfur dioxide (acid rain)'),
            'NOx_kg_per_t_Cu': ('NOₓ Emissions', 'kg NOₓ/tonne Cu', 'Nitrogen oxides (smog)'),
            'PM25_kg_per_t_Cu': ('PM2.5 Emissions', 'kg PM2.5/tonne Cu', 'Fine particulate matter'),
            'Water_Discharge_m3_per_t_Cu': ('Water Discharge', 'm³ water/tonne Cu', 'Process water discharge')
        }
        
        # Calculate total impacts
        total_impacts = {}
        for target, value in self.predictions.items():
            total_value = value * copper_qty
            name, unit, description = impact_info[target]
            total_unit = unit.replace('/tonne Cu', ' total')
            total_impacts[name] = {
                'value': total_value,
                'unit': total_unit,
                'description': description
            }
        
        # Calculate impact assessment
        co2_equiv = (self.predictions['Direct_CO2_kg_per_t_Cu'] + 
                     self.predictions['CH4_kg_per_t_Cu'] * 25 +  # CH4 GWP
                     self.predictions['N2O_kg_per_t_Cu'] * 298)  # N2O GWP
        
        air_quality_impact = (self.predictions['SO2_kg_per_t_Cu'] + 
                             self.predictions['NOx_kg_per_t_Cu'] + 
                             self.predictions['PM25_kg_per_t_Cu'])
        
        impact_assessment = {
            'carbon_footprint': {
                'value': co2_equiv,
                'unit': 'kg CO₂-eq/tonne Cu',
                'description': 'Total greenhouse gas emissions in CO2 equivalents'
            },
            'air_quality_impact': {
                'value': air_quality_impact,
                'unit': 'kg pollutants/tonne Cu',
                'description': 'Combined air pollutants affecting air quality'
            },
            'water_impact': {
                'value': self.predictions['Water_Discharge_m3_per_t_Cu'],
                'unit': 'm³/tonne Cu',
                'description': 'Water discharge per tonne of copper'
            }
        }
        
        # Performance benchmarking
        co2_benchmark = 3500  # Typical CO2 emissions for copper
        water_benchmark = 15   # Typical water usage
        
        benchmarking = {}
        if self.predictions['Direct_CO2_kg_per_t_Cu'] < co2_benchmark * 0.8:
            benchmarking['co2_performance'] = "Excellent CO₂ performance (20% below typical)"
        elif self.predictions['Direct_CO2_kg_per_t_Cu'] < co2_benchmark:
            benchmarking['co2_performance'] = "Good CO₂ performance (below typical)"
        else:
            benchmarking['co2_performance'] = "High CO₂ emissions (above typical)"
        
        if self.predictions['Water_Discharge_m3_per_t_Cu'] < water_benchmark * 0.8:
            benchmarking['water_performance'] = "Excellent water efficiency (20% below typical)"
        elif self.predictions['Water_Discharge_m3_per_t_Cu'] < water_benchmark:
            benchmarking['water_performance'] = "Good water efficiency (below typical)"
        else:
            benchmarking['water_performance'] = "High water usage (above typical)"
        
        # Improvement recommendations
        recommendations = []
        if self.user_inputs['Refining_Renewable_Electricity_percent'] < 30:
            recommendations.append(f"Consider increasing renewable energy share (currently {self.user_inputs['Refining_Renewable_Electricity_percent']:.1f}%)")
        
        if self.user_inputs['Water_Recycling_Rate_percent'] < 85:
            recommendations.append(f"Improve water recycling (currently {self.user_inputs['Water_Recycling_Rate_percent']:.1f}%)")
        
        if self.user_inputs['Refining_Scrap_Input_percent'] < 20:
            recommendations.append(f"Increase scrap input for circular economy (currently {self.user_inputs['Refining_Scrap_Input_percent']:.1f}%)")
        
        if self.user_inputs['Smelting_SO2_Capture_Efficiency_percent'] < 95:
            recommendations.append(f"Improve SO₂ capture efficiency (currently {self.user_inputs['Smelting_SO2_Capture_Efficiency_percent']:.1f}%)")
        
        # Prepare clean output
        clean_inputs = {k: float(v) if isinstance(v, (np.float32, np.float64, np.int32, np.int64)) else v for k, v in self.user_inputs.items()}
        clean_predictions = {k: float(v) for k, v in self.predictions.items()}
        
        result = {
            'production_scenario': {
                'copper_quantity_tonnes': copper_qty,
                'region': self.indian_regions[self.user_inputs['Geographic_Region']],
                'system_boundary': self.user_inputs['System_Boundary']
            },
            'inputs': clean_inputs,
            'predictions_per_tonne': clean_predictions,
            'total_environmental_impacts': total_impacts,
            'impact_assessment': impact_assessment,
            'performance_benchmarking': benchmarking,
            'improvement_recommendations': recommendations
        }
        return result
    """Interactive demo for comprehensive LCA predictions"""
    
    def __init__(self):
        self.model = None
        self.model_data = None
        self.user_inputs = {}
        self.predictions = None
        
        # Indian regions and their characteristics
        self.indian_regions = {
            'odisha_kendujhar': 'Odisha (Kendujhar) - Major iron ore region with copper deposits',
            'jharkhand_singhbhum': 'Jharkhand (Singhbhum) - Rich copper belt, traditional mining area',
            'rajasthan_khetri': 'Rajasthan (Khetri) - Copper mining with high solar potential',
            'karnataka_chitradurga': 'Karnataka (Chitradurga) - Emerging copper region',
            'chhattisgarh_bastar': 'Chhattisgarh (Bastar) - Mineral-rich region with copper deposits',
            'madhya_pradesh_malanjkhand': 'Madhya Pradesh (Malanjkhand) - Significant copper operations'
        }
        
        # Process route explanations
        self.process_routes = {
            'flotation': 'Flotation - Traditional method, good for sulfide ores (85-95% recovery)',
            'heap_leach': 'Heap Leaching - Cost-effective for low-grade ores (70-85% recovery)',
            'sx_ew': 'SX-EW (Solvent Extraction-Electrowinning) - Modern method (88-98% recovery)'
        }
        
        # Fuel type descriptions
        self.fuel_types = {
            'coal': 'Coal - Traditional fuel, high emissions but readily available in India',
            'heavy_fuel_oil': 'Heavy Fuel Oil - Liquid fuel, moderate emissions',
            'natural_gas': 'Natural Gas - Cleaner burning, lower emissions',
            'electricity': 'Electricity - Grid power (mix of coal, renewable sources)',
            'mixed_fuels': 'Mixed Fuels - Combination of different fuel sources'
        }
        
        # Load the trained model
        self.load_model()
    
    def load_model(self):
        """Load the trained enhanced multi-target model"""
        try:
            # Get the directory where this script is located
            script_dir = os.path.dirname(os.path.abspath(__file__))
            model_file = os.path.join(script_dir, 'enhanced_multitarget_lca_model_20250915_155748.pth')
            print("🔄 Loading enhanced LCA model...")
            print(f"📁 Looking for model at: {model_file}")
            self.model_data = torch.load(model_file, map_location='cpu', weights_only=False)
            
            # Reconstruct model
            arch = self.model_data['model_architecture']
            self.model = MultiTargetLCAModel(
                arch['input_dim'], 
                arch['shared_dims'], 
                arch['specialist_dims'], 
                arch['output_dim']
            )
            self.model.load_state_dict(self.model_data['model_state_dict'])
            self.model.eval()
            
            print("✅ Enhanced LCA model loaded successfully!")
            print(f"📊 Model supports {arch['input_dim']} input features")
            print(f"🎯 Predicts {arch['output_dim']} environmental outputs")
            
        except FileNotFoundError:
            print("❌ Model file not found. Please run enhanced_multitarget_trainer.py first.")
            return False
        except Exception as e:
            print(f"❌ Error loading model: {e}")
            return False
        
        return True
    
    def print_header(self):
        """Print demo header"""
        print("\n" + "="*80)
        print("🏭 COMPREHENSIVE INDIAN COPPER LCA PREDICTION SYSTEM")
        print("🇮🇳 Enhanced Multi-Target Model with 98.8% Accuracy")
        print("="*80)
        print("📋 This system predicts comprehensive environmental impacts for copper production")
        print("🎯 Covers: CO₂, CH₄, N₂O, SO₂, NOₓ, PM2.5, and Water Discharge")
        print("🌏 Optimized for Indian copper industry conditions")
        print("="*80)
    
    def get_general_parameters(self):
        """Collect general LCA parameters"""
        print("\n🔰 STEP 1: GENERAL PARAMETERS")
        print("-" * 40)
        
        # Copper quantity
        while True:
            try:
                quantity = float(input("📊 Enter copper quantity to produce (tonnes) [1000]: ") or 1000)
                if quantity > 0:
                    self.user_inputs['Copper_Quantity_tonnes'] = quantity
                    break
                else:
                    print("❌ Please enter a positive quantity.")
            except ValueError:
                print("❌ Please enter a valid number.")
        
        # System boundary
        print("\n🔄 System Boundary Options:")
        boundaries = ['cradle_to_gate', 'cradle_to_grave', 'gate_to_gate', 'cradle_to_cradle']
        boundary_desc = {
            'cradle_to_gate': 'Raw material extraction to factory gate',
            'cradle_to_grave': 'Raw materials to end-of-life disposal',
            'gate_to_gate': 'Manufacturing processes only',
            'cradle_to_cradle': 'Including recycling and circular economy'
        }
        
        for i, boundary in enumerate(boundaries, 1):
            print(f"   {i}. {boundary} - {boundary_desc[boundary]}")
        
        while True:
            try:
                choice = int(input("\nSelect system boundary (1-4) [1]: ") or 1) - 1
                if 0 <= choice < len(boundaries):
                    self.user_inputs['System_Boundary'] = boundaries[choice]
                    print(f"✅ Selected: {boundaries[choice]}")
                    break
                else:
                    print("❌ Please enter 1, 2, 3, or 4.")
            except ValueError:
                print("❌ Please enter a valid number.")
        
        # Geographic region
        print("\n🌏 Indian Copper Regions:")
        regions = list(self.indian_regions.keys())
        for i, (region, desc) in enumerate(self.indian_regions.items(), 1):
            print(f"   {i}. {desc}")
        
        while True:
            try:
                choice = int(input(f"\nSelect region (1-{len(regions)}) [2]: ") or 2) - 1
                if 0 <= choice < len(regions):
                    self.user_inputs['Geographic_Region'] = regions[choice]
                    print(f"✅ Selected: {self.indian_regions[regions[choice]]}")
                    break
                else:
                    print(f"❌ Please enter 1-{len(regions)}.")
            except ValueError:
                print("❌ Please enter a valid number.")
    
    def get_mining_parameters(self):
        """Collect mining and extraction parameters"""
        print("\n⛏️  STEP 2: MINING & EXTRACTION PARAMETERS")
        print("-" * 45)
        
        # Ore grade
        while True:
            try:
                ore_grade = float(input("📊 Ore grade (% copper content) [1.5]: ") or 1.5)
                if 0.1 <= ore_grade <= 5.0:
                    self.user_inputs['Ore_Grade_percent'] = ore_grade
                    break
                else:
                    print("❌ Ore grade should be between 0.1% and 5.0%.")
            except ValueError:
                print("❌ Please enter a valid number.")
        
        # Stripping ratio
        while True:
            try:
                stripping_ratio = float(input("🏔️  Stripping ratio (tonnes waste/tonne ore) [2.5]: ") or 2.5)
                if 0.5 <= stripping_ratio <= 10.0:
                    self.user_inputs['Stripping_Ratio_t_waste_per_t_ore'] = stripping_ratio
                    break
                else:
                    print("❌ Stripping ratio should be between 0.5 and 10.0.")
            except ValueError:
                print("❌ Please enter a valid number.")
        
        # Mining method
        print("\n⛏️  Mining Method Options:")
        methods = ['open_pit', 'underground', 'mixed']
        method_desc = {
            'open_pit': 'Open Pit - Surface mining, suitable for shallow deposits',
            'underground': 'Underground - Deep mining, higher energy consumption',
            'mixed': 'Mixed Methods - Combination of open pit and underground'
        }
        
        for i, method in enumerate(methods, 1):
            print(f"   {i}. {method_desc[method]}")
        
        while True:
            try:
                choice = int(input("\nSelect mining method (1-3) [1]: ") or 1) - 1
                if 0 <= choice < len(methods):
                    self.user_inputs['Mining_Method'] = methods[choice]
                    print(f"✅ Selected: {method_desc[methods[choice]]}")
                    break
                else:
                    print("❌ Please enter 1, 2, or 3.")
            except ValueError:
                print("❌ Please enter a valid number.")
        
        # Energy consumption parameters
        while True:
            try:
                elec = float(input("⚡ Mining electricity consumption (kWh/tonne ore) [60]: ") or 60)
                if 10 <= elec <= 200:
                    self.user_inputs['Mining_Electricity_kWh_per_t_ore'] = elec
                    break
                else:
                    print("❌ Should be between 10-200 kWh/tonne.")
            except ValueError:
                print("❌ Please enter a valid number.")
        
        while True:
            try:
                diesel = float(input("🛢️  Mining diesel consumption (L/tonne ore) [12]: ") or 12)
                if 2 <= diesel <= 30:
                    self.user_inputs['Mining_Diesel_L_per_t_ore'] = diesel
                    break
                else:
                    print("❌ Should be between 2-30 L/tonne.")
            except ValueError:
                print("❌ Please enter a valid number.")
        
        while True:
            try:
                explosives = float(input("💥 Explosives consumption (kg/tonne ore) [1.2]: ") or 1.2)
                if 0.1 <= explosives <= 5.0:
                    self.user_inputs['Mining_Explosives_kg_per_t_ore'] = explosives
                    break
                else:
                    print("❌ Should be between 0.1-5.0 kg/tonne.")
            except ValueError:
                print("❌ Please enter a valid number.")
    
    def get_concentration_parameters(self):
        """Collect concentration/beneficiation parameters"""
        print("\n🏭 STEP 3: CONCENTRATION (BENEFICIATION) PARAMETERS")
        print("-" * 50)
        
        # Process route
        print("🔄 Concentration Process Routes:")
        routes = list(self.process_routes.keys())
        for i, (route, desc) in enumerate(self.process_routes.items(), 1):
            print(f"   {i}. {desc}")
        
        while True:
            try:
                choice = int(input("\nSelect process route (1-3) [1]: ") or 1) - 1
                if 0 <= choice < len(routes):
                    self.user_inputs['Concentration_Process_Route'] = routes[choice]
                    print(f"✅ Selected: {self.process_routes[routes[choice]]}")
                    break
                else:
                    print("❌ Please enter 1, 2, or 3.")
            except ValueError:
                print("❌ Please enter a valid number.")
        
        # Recovery rate
        while True:
            try:
                recovery = float(input("📈 Recovery rate (%) [90]: ") or 90)
                if 60 <= recovery <= 99:
                    self.user_inputs['Concentration_Recovery_Rate_percent'] = recovery
                    break
                else:
                    print("❌ Recovery rate should be between 60-99%.")
            except ValueError:
                print("❌ Please enter a valid number.")
        
        # Water recycling rate
        while True:
            try:
                water_recycling = float(input("💧 Water recycling rate (%) [80]: ") or 80)
                if 40 <= water_recycling <= 95:
                    self.user_inputs['Water_Recycling_Rate_percent'] = water_recycling
                    break
                else:
                    print("❌ Water recycling rate should be between 40-95%.")
            except ValueError:
                print("❌ Please enter a valid number.")
        
        # Electricity and reagent consumption
        while True:
            try:
                elec = float(input("⚡ Concentration electricity (kWh/tonne ore) [30]: ") or 30)
                if 5 <= elec <= 80:
                    self.user_inputs['Concentration_Electricity_kWh_per_t_ore'] = elec
                    break
                else:
                    print("❌ Should be between 5-80 kWh/tonne.")
            except ValueError:
                print("❌ Please enter a valid number.")
        
        while True:
            try:
                reagents = float(input("🧪 Reagent consumption (kg/tonne ore) [2.5]: ") or 2.5)
                if 0.5 <= reagents <= 10:
                    self.user_inputs['Concentration_Reagent_kg_per_t_ore'] = reagents
                    break
                else:
                    print("❌ Should be between 0.5-10 kg/tonne.")
            except ValueError:
                print("❌ Please enter a valid number.")
    
    def get_smelting_parameters(self):
        """Collect smelting parameters"""
        print("\n🔥 STEP 4: SMELTING PARAMETERS")
        print("-" * 35)
        
        # Energy intensity
        while True:
            try:
                energy = float(input("🔥 Smelting energy intensity (MJ/tonne concentrate) [3500]: ") or 3500)
                if 2000 <= energy <= 6000:
                    self.user_inputs['Smelting_Energy_Intensity_MJ_per_t_concentrate'] = energy
                    break
                else:
                    print("❌ Should be between 2000-6000 MJ/tonne.")
            except ValueError:
                print("❌ Please enter a valid number.")
        
        # Fuel type
        print("\n⛽ Fuel Type Options:")
        fuels = list(self.fuel_types.keys())
        for i, (fuel, desc) in enumerate(self.fuel_types.items(), 1):
            print(f"   {i}. {desc}")
        
        while True:
            try:
                choice = int(input("\nSelect fuel type (1-5) [1]: ") or 1) - 1
                if 0 <= choice < len(fuels):
                    self.user_inputs['Smelting_Fuel_Type'] = fuels[choice]
                    print(f"✅ Selected: {self.fuel_types[fuels[choice]]}")
                    break
                else:
                    print("❌ Please enter 1-5.")
            except ValueError:
                print("❌ Please enter a valid number.")
        
        # Electricity use
        while True:
            try:
                elec = float(input("⚡ Smelting electricity use (kWh/tonne) [200]: ") or 200)
                if 50 <= elec <= 500:
                    self.user_inputs['Smelting_Electricity_kWh_per_t'] = elec
                    break
                else:
                    print("❌ Should be between 50-500 kWh/tonne.")
            except ValueError:
                print("❌ Please enter a valid number.")
        
        # SO2 capture efficiency
        while True:
            try:
                so2_capture = float(input("🌬️  SO₂ capture efficiency (%) [95]: ") or 95)
                if 80 <= so2_capture <= 99:
                    self.user_inputs['Smelting_SO2_Capture_Efficiency_percent'] = so2_capture
                    break
                else:
                    print("❌ Should be between 80-99%.")
            except ValueError:
                print("❌ Please enter a valid number.")
    
    def get_refining_parameters(self):
        """Collect refining parameters"""
        print("\n🔬 STEP 5: REFINING PARAMETERS")
        print("-" * 35)
        
        # Electricity consumption
        while True:
            try:
                elec = float(input("⚡ Refining electricity consumption (kWh/tonne Cu) [2000]: ") or 2000)
                if 1500 <= elec <= 3000:
                    self.user_inputs['Refining_Electricity_kWh_per_t_Cu'] = elec
                    break
                else:
                    print("❌ Should be between 1500-3000 kWh/tonne.")
            except ValueError:
                print("❌ Please enter a valid number.")
        
        # Renewable electricity share
        while True:
            try:
                renewable = float(input("🌱 Renewable electricity share (%) [20]: ") or 20)
                if 0 <= renewable <= 80:
                    self.user_inputs['Refining_Renewable_Electricity_percent'] = renewable
                    break
                else:
                    print("❌ Should be between 0-80%.")
            except ValueError:
                print("❌ Please enter a valid number.")
        
        # Scrap input share
        while True:
            try:
                scrap = float(input("♻️  Scrap input share (%) [15]: ") or 15)
                if 0 <= scrap <= 40:
                    self.user_inputs['Refining_Scrap_Input_percent'] = scrap
                    break
                else:
                    print("❌ Should be between 0-40%.")
            except ValueError:
                print("❌ Please enter a valid number.")
    
    def get_manufacturing_parameters(self):
        """Collect manufacturing parameters"""
        print("\n🏭 STEP 6: MANUFACTURING PARAMETERS")
        print("-" * 40)
        
        # Product type
        print("📦 Product Type Options:")
        products = ['copper_wire', 'copper_tube', 'copper_sheet', 'copper_plate', 'electrical_components']
        product_desc = {
            'copper_wire': 'Copper Wire - Electrical applications',
            'copper_tube': 'Copper Tube - Plumbing and HVAC',
            'copper_sheet': 'Copper Sheet - Construction and roofing',
            'copper_plate': 'Copper Plate - Heavy industrial applications',
            'electrical_components': 'Electrical Components - Electronics industry'
        }
        
        for i, product in enumerate(products, 1):
            print(f"   {i}. {product_desc[product]}")
        
        while True:
            try:
                choice = int(input("\nSelect product type (1-5) [2]: ") or 2) - 1
                if 0 <= choice < len(products):
                    self.user_inputs['Manufacturing_Product_Type'] = products[choice]
                    print(f"✅ Selected: {product_desc[products[choice]]}")
                    break
                else:
                    print("❌ Please enter 1-5.")
            except ValueError:
                print("❌ Please enter a valid number.")
        
        # Energy consumption
        while True:
            try:
                energy = float(input("⚡ Manufacturing energy (kWh/tonne product) [1000]: ") or 1000)
                if 400 <= energy <= 2000:
                    self.user_inputs['Manufacturing_Energy_kWh_per_t_product'] = energy
                    break
                else:
                    print("❌ Should be between 400-2000 kWh/tonne.")
            except ValueError:
                print("❌ Please enter a valid number.")
        
        # Packaging type
        print("\n📦 Packaging Type Options:")
        packaging = ['bulk_no_packaging', 'steel_drums', 'wooden_crates_pine', 'cardboard_recycled', 'plastic_hdpe']
        packaging_desc = {
            'bulk_no_packaging': 'Bulk (No Packaging) - Most environmentally friendly',
            'steel_drums': 'Steel Drums - Durable, recyclable',
            'wooden_crates_pine': 'Wooden Crates (Pine) - Natural material',
            'cardboard_recycled': 'Recycled Cardboard - Sustainable option',
            'plastic_hdpe': 'Plastic HDPE - Lightweight but less sustainable'
        }
        
        for i, pack in enumerate(packaging, 1):
            print(f"   {i}. {packaging_desc[pack]}")
        
        while True:
            try:
                choice = int(input("\nSelect packaging type (1-5) [1]: ") or 1) - 1
                if 0 <= choice < len(packaging):
                    self.user_inputs['Manufacturing_Packaging_Type'] = packaging[choice]
                    print(f"✅ Selected: {packaging_desc[packaging[choice]]}")
                    break
                else:
                    print("❌ Please enter 1-5.")
            except ValueError:
                print("❌ Please enter a valid number.")
    
    def get_recycling_parameters(self):
        """Collect recycling and circularity parameters"""
        print("\n♻️  STEP 7: RECYCLING & CIRCULARITY PARAMETERS")
        print("-" * 45)
        
        # Use same scrap input as refining
        self.user_inputs['Recycling_Scrap_Input_percent'] = self.user_inputs['Refining_Scrap_Input_percent']
        print(f"📊 Scrap input percentage: {self.user_inputs['Recycling_Scrap_Input_percent']:.1f}% (from refining)")
        
        # Collection rate
        while True:
            try:
                collection = float(input("📥 Collection rate (%) [85]: ") or 85)
                if 60 <= collection <= 95:
                    self.user_inputs['Recycling_Collection_Rate_percent'] = collection
                    break
                else:
                    print("❌ Should be between 60-95%.")
            except ValueError:
                print("❌ Please enter a valid number.")
        
        # Recycling efficiency
        while True:
            try:
                efficiency = float(input("🔄 Recycling efficiency (%) [95]: ") or 95)
                if 85 <= efficiency <= 99:
                    self.user_inputs['Recycling_Efficiency_percent'] = efficiency
                    break
                else:
                    print("❌ Should be between 85-99%.")
            except ValueError:
                print("❌ Please enter a valid number.")
    
    def get_transport_parameters(self):
        """Collect comprehensive transport parameters"""
        print("\n🚚 STEP 8: TRANSPORT PARAMETERS")
        print("-" * 35)
        
        # Check if transport is applicable
        if self.user_inputs['System_Boundary'] in ['cradle_to_grave', 'cradle_to_cradle']:
            print("🚛 Transport is included in your selected system boundary")
            
            # Transport mode
            print("\n🚚 Transport Mode Options:")
            modes = ['road_truck', 'rail', 'ship_coastal', 'multimodal_optimized', 'pipeline', 'inland_waterway']
            mode_desc = {
                'road_truck': 'Road Truck - Flexible door-to-door service',
                'rail': 'Rail Transport - Efficient for long distances',
                'ship_coastal': 'Coastal Shipping - Very efficient for port-to-port',
                'multimodal_optimized': 'Multimodal - Best combination of modes',
                'pipeline': 'Pipeline - For slurry or liquid transport',
                'inland_waterway': 'Inland Waterway - Rivers and canals'
            }
            
            for i, mode in enumerate(modes, 1):
                print(f"   {i}. {mode_desc[mode]}")
            
            while True:
                try:
                    choice = int(input("\nSelect transport mode (1-6) [1]: ") or 1) - 1
                    if 0 <= choice < len(modes):
                        self.user_inputs['Transport_Mode'] = modes[choice]
                        print(f"✅ Selected: {mode_desc[modes[choice]]}")
                        break
                    else:
                        print("❌ Please enter 1-6.")
                except ValueError:
                    print("❌ Please enter a valid number.")
            
            # Transport fuel type based on selected mode
            selected_mode = self.user_inputs['Transport_Mode']
            print(f"\n⛽ Fuel Type Options for {selected_mode.replace('_', ' ').title()}:")
            
            if selected_mode == 'road_truck':
                fuels = ['diesel', 'cng', 'electric', 'hybrid_diesel', 'lng']
                fuel_desc = {
                    'diesel': 'Diesel - Conventional fuel, widely available',
                    'cng': 'CNG (Compressed Natural Gas) - Cleaner alternative',
                    'electric': 'Electric - Zero direct emissions, limited range',
                    'hybrid_diesel': 'Hybrid Diesel - Fuel efficient combination',
                    'lng': 'LNG (Liquefied Natural Gas) - Clean burning fuel'
                }
            elif selected_mode == 'rail':
                fuels = ['diesel', 'electric', 'hybrid']
                fuel_desc = {
                    'diesel': 'Diesel Locomotive - Traditional rail power',
                    'electric': 'Electric Train - Clean and efficient',
                    'hybrid': 'Hybrid System - Diesel-electric combination'
                }
            elif selected_mode == 'ship_coastal':
                fuels = ['heavy_fuel_oil', 'marine_diesel', 'lng', 'methanol']
                fuel_desc = {
                    'heavy_fuel_oil': 'Heavy Fuel Oil - Standard marine fuel',
                    'marine_diesel': 'Marine Diesel - Cleaner marine option',
                    'lng': 'LNG - Clean marine fuel',
                    'methanol': 'Methanol - Green shipping fuel'
                }
            elif selected_mode == 'multimodal_optimized':
                fuels = ['mixed_optimized', 'electric_priority', 'low_carbon_mix']
                fuel_desc = {
                    'mixed_optimized': 'Mixed Optimized - Best fuel per segment',
                    'electric_priority': 'Electric Priority - Maximum electrification',
                    'low_carbon_mix': 'Low Carbon Mix - Renewable-focused combination'
                }
            elif selected_mode == 'pipeline':
                fuels = ['electric_pumping']
                fuel_desc = {
                    'electric_pumping': 'Electric Pumping - Grid-powered transport'
                }
            elif selected_mode == 'inland_waterway':
                fuels = ['marine_diesel', 'biodiesel', 'electric_hybrid']
                fuel_desc = {
                    'marine_diesel': 'Marine Diesel - Standard waterway fuel',
                    'biodiesel': 'Biodiesel - Renewable waterway fuel',
                    'electric_hybrid': 'Electric Hybrid - Clean waterway option'
                }
            
            for i, fuel in enumerate(fuels, 1):
                print(f"   {i}. {fuel_desc[fuel]}")
            
            while True:
                try:
                    choice = int(input(f"\nSelect fuel type (1-{len(fuels)}) [1]: ") or 1) - 1
                    if 0 <= choice < len(fuels):
                        self.user_inputs['Transport_Fuel_Type'] = fuels[choice]
                        print(f"✅ Selected: {fuel_desc[fuels[choice]]}")
                        break
                    else:
                        print(f"❌ Please enter 1-{len(fuels)}.")
                except ValueError:
                    print("❌ Please enter a valid number.")
            
            # Transport distance
            while True:
                try:
                    distance = float(input("📏 Transport distance (km) [500]: ") or 500)
                    if 50 <= distance <= 2000:
                        self.user_inputs['Transport_Distance_km'] = distance
                        break
                    else:
                        print("❌ Should be between 50-2000 km.")
                except ValueError:
                    print("❌ Please enter a valid number.")
            
            # Load factor
            while True:
                try:
                    load_factor = float(input("📦 Load factor - capacity utilization (%) [85]: ") or 85)
                    if 50 <= load_factor <= 100:
                        self.user_inputs['Transport_Load_Factor_percent'] = load_factor
                        break
                    else:
                        print("❌ Should be between 50-100%.")
                except ValueError:
                    print("❌ Please enter a valid number.")
            
            # Calculate transport efficiency (done automatically in feature engineering)
            
        else:
            print("ℹ️  Transport not applicable for selected system boundary")
            self.user_inputs['Transport_Mode'] = 'not_applicable'
            self.user_inputs['Transport_Fuel_Type'] = 'not_applicable'
            self.user_inputs['Transport_Distance_km'] = 0
            self.user_inputs['Transport_Load_Factor_percent'] = 0
    
    def engineer_features(self, inputs_df):
        """Engineer the same features as in training"""
        df = inputs_df.copy()
        
        # Energy intensity features
        df['Total_Energy_Intensity'] = (
            df['Mining_Electricity_kWh_per_t_ore'] + 
            df['Concentration_Electricity_kWh_per_t_ore'] +
            df['Smelting_Electricity_kWh_per_t'] +
            df['Refining_Electricity_kWh_per_t_Cu'] +
            df['Manufacturing_Energy_kWh_per_t_product']
        )
        
        # Ore processing efficiency
        df['Ore_Processing_Efficiency'] = (
            df['Ore_Grade_percent'] * df['Concentration_Recovery_Rate_percent'] / 100
        )
        
        # Energy per copper unit
        df['Energy_per_Cu'] = (
            df['Total_Energy_Intensity'] / (df['Ore_Grade_percent'] + 0.01)
        )
        
        # Smelting energy concentration
        df['Smelting_Energy_Concentration'] = (
            df['Smelting_Energy_Intensity_MJ_per_t_concentrate'] / 
            (df['Smelting_Electricity_kWh_per_t'] + 1)
        )
        
        # Water efficiency
        df['Water_Efficiency'] = (
            df['Water_Recycling_Rate_percent'] / 
            (100 - df['Water_Recycling_Rate_percent'] + 1)
        )
        
        # Renewable energy effectiveness
        df['Renewable_Impact'] = (
            df['Refining_Renewable_Electricity_percent'] * 
            df['Refining_Electricity_kWh_per_t_Cu'] / 100
        )
        
        # SO2 capture effectiveness
        df['SO2_Capture_Effectiveness'] = (
            df['Smelting_SO2_Capture_Efficiency_percent'] / 100 *
            df['Smelting_Energy_Intensity_MJ_per_t_concentrate']
        )
        
        # Energy grade ratio
        df['Energy_Grade_Ratio'] = (
            (df['Mining_Electricity_kWh_per_t_ore'] + 
             df['Concentration_Electricity_kWh_per_t_ore']) /
            (df['Ore_Grade_percent'] + 0.01)
        )
        
        # Scrap utilization
        df['Scrap_Utilization'] = (
            df['Refining_Scrap_Input_percent'] * 
            df['Recycling_Efficiency_percent'] / 100
        )
        
        # Transport efficiency
        if 'Transport_Load_Factor_percent' in df.columns:
            df['Transport_Efficiency'] = np.where(
                df['Transport_Distance_km'] > 0,
                df['Copper_Quantity_tonnes'] * df['Transport_Load_Factor_percent'] / 100 / (df['Transport_Distance_km'] + 1),
                df['Copper_Quantity_tonnes']
            )
        else:
            df['Transport_Efficiency'] = np.where(
                df['Transport_Distance_km'] > 0,
                df['Copper_Quantity_tonnes'] / (df['Transport_Distance_km'] + 1),
                df['Copper_Quantity_tonnes']
            )
        
        return df
    
    def predict_environmental_impacts(self):
        """Make predictions using the trained model"""
        if self.model is None:
            print("❌ Model not loaded!")
            return
        
        print("\n🔄 Processing inputs and making predictions...")
        
        # Create input dataframe
        inputs_df = pd.DataFrame([self.user_inputs])
        
        # Engineer features
        inputs_df = self.engineer_features(inputs_df)
        
        # One-hot encode categorical features (same as training)
        categorical_columns = [
            'System_Boundary', 'Geographic_Region', 'Mining_Method',
            'Concentration_Process_Route', 'Smelting_Fuel_Type',
            'Manufacturing_Product_Type', 'Manufacturing_Packaging_Type',
            'Transport_Mode', 'Transport_Fuel_Type'
        ]
        
        for col in categorical_columns:
            if col in inputs_df.columns:
                dummies = pd.get_dummies(inputs_df[col], prefix=col)
                inputs_df = pd.concat([inputs_df, dummies], axis=1)
                inputs_df.drop(col, axis=1, inplace=True)
        
        # Ensure all required columns are present (pad with zeros for missing categories)
        feature_columns = self.model_data['feature_columns']
        for col in feature_columns:
            if col not in inputs_df.columns:
                inputs_df[col] = 0
        
        # Select and order features
        inputs_df = inputs_df[feature_columns]
        
        # Scale features
        feature_scaler = self.model_data['feature_scaler']
        inputs_scaled = feature_scaler.transform(inputs_df)
        
        # Convert to tensor and predict
        inputs_tensor = torch.FloatTensor(inputs_scaled)
        
        with torch.no_grad():
            predictions_scaled = self.model(inputs_tensor).numpy()
        
        # Inverse transform predictions
        target_columns = self.model_data['target_columns']
        target_scalers = self.model_data['target_scalers']
        
        predictions_original = np.zeros_like(predictions_scaled)
        for i, target in enumerate(target_columns):
            predictions_original[0, i] = target_scalers[target].inverse_transform(
                predictions_scaled[0, i].reshape(-1, 1)
            )[0]
        
        # Store predictions
        self.predictions = {}
        for i, target in enumerate(target_columns):
            self.predictions[target] = float(predictions_original[0, i])  # Convert to Python float
        
        print("✅ Predictions completed!")
    
    def display_results(self):
        """Display comprehensive results"""
        if self.predictions is None:
            print("❌ No predictions available!")
            return
        
        print("\n" + "="*80)
        print("🎯 COMPREHENSIVE ENVIRONMENTAL IMPACT PREDICTIONS")
        print("="*80)
        
        # Summary information
        copper_qty = self.user_inputs['Copper_Quantity_tonnes']
        print(f"📊 Production Scenario: {copper_qty:.1f} tonnes of copper")
        print(f"🌏 Region: {self.indian_regions[self.user_inputs['Geographic_Region']]}")
        print(f"🔄 System Boundary: {self.user_inputs['System_Boundary']}")
        
        print(f"\n🎯 ENVIRONMENTAL IMPACTS PER TONNE OF COPPER:")
        print("-" * 60)
        
        # Environmental outputs with units and explanations
        impact_info = {
            'Direct_CO2_kg_per_t_Cu': ('CO₂ Emissions', 'kg CO₂/tonne Cu', 'Primary greenhouse gas'),
            'CH4_kg_per_t_Cu': ('CH₄ Emissions', 'kg CH₄/tonne Cu', 'Methane (potent greenhouse gas)'),
            'N2O_kg_per_t_Cu': ('N₂O Emissions', 'kg N₂O/tonne Cu', 'Nitrous oxide (greenhouse gas)'),
            'SO2_kg_per_t_Cu': ('SO₂ Emissions', 'kg SO₂/tonne Cu', 'Sulfur dioxide (acid rain)'),
            'NOx_kg_per_t_Cu': ('NOₓ Emissions', 'kg NOₓ/tonne Cu', 'Nitrogen oxides (smog)'),
            'PM25_kg_per_t_Cu': ('PM2.5 Emissions', 'kg PM2.5/tonne Cu', 'Fine particulate matter'),
            'Water_Discharge_m3_per_t_Cu': ('Water Discharge', 'm³ water/tonne Cu', 'Process water discharge')
        }
        
        for target, value in self.predictions.items():
            name, unit, description = impact_info[target]
            print(f"{name:<20}: {value:>10.4f} {unit:<20} - {description}")
        
        print(f"\n📊 TOTAL ENVIRONMENTAL IMPACTS FOR {copper_qty:.1f} TONNES:")
        print("-" * 60)
        
        total_impacts = {}
        for target, value in self.predictions.items():
            total_value = value * copper_qty
            name, unit, description = impact_info[target]
            total_unit = unit.replace('/tonne Cu', ' total')
            total_impacts[name] = (total_value, total_unit)
            print(f"{name:<20}: {total_value:>12.2f} {total_unit}")
        
        # Environmental impact categories
        print(f"\n🌍 IMPACT ASSESSMENT:")
        print("-" * 40)
        
        # Carbon footprint
        co2_equiv = (self.predictions['Direct_CO2_kg_per_t_Cu'] + 
                     self.predictions['CH4_kg_per_t_Cu'] * 25 +  # CH4 GWP
                     self.predictions['N2O_kg_per_t_Cu'] * 298)  # N2O GWP
        
        print(f"🌡️  Carbon Footprint (CO₂ equiv): {co2_equiv:.2f} kg CO₂-eq/tonne Cu")
        print(f"💨 Air Quality Impact: {self.predictions['SO2_kg_per_t_Cu'] + self.predictions['NOx_kg_per_t_Cu'] + self.predictions['PM25_kg_per_t_Cu']:.4f} kg pollutants/tonne Cu")
        print(f"💧 Water Impact: {self.predictions['Water_Discharge_m3_per_t_Cu']:.2f} m³/tonne Cu")
        
        # Benchmarking
        print(f"\n📈 PERFORMANCE BENCHMARKING:")
        print("-" * 40)
        
        # Simple benchmarking against typical values
        co2_benchmark = 3500  # Typical CO2 emissions for copper
        water_benchmark = 15   # Typical water usage
        
        if self.predictions['Direct_CO2_kg_per_t_Cu'] < co2_benchmark * 0.8:
            print(f"✅ Excellent CO₂ performance (20% below typical)")
        elif self.predictions['Direct_CO2_kg_per_t_Cu'] < co2_benchmark:
            print(f"✅ Good CO₂ performance (below typical)")
        else:
            print(f"⚠️  High CO₂ emissions (above typical)")
        
        if self.predictions['Water_Discharge_m3_per_t_Cu'] < water_benchmark * 0.8:
            print(f"✅ Excellent water efficiency (20% below typical)")
        elif self.predictions['Water_Discharge_m3_per_t_Cu'] < water_benchmark:
            print(f"✅ Good water efficiency (below typical)")
        else:
            print(f"⚠️  High water usage (above typical)")
        
        # Recommendations
        print(f"\n💡 IMPROVEMENT RECOMMENDATIONS:")
        print("-" * 40)
        
        if self.user_inputs['Refining_Renewable_Electricity_percent'] < 30:
            print(f"🌱 Consider increasing renewable energy share (currently {self.user_inputs['Refining_Renewable_Electricity_percent']:.1f}%)")
        
        if self.user_inputs['Water_Recycling_Rate_percent'] < 85:
            print(f"💧 Improve water recycling (currently {self.user_inputs['Water_Recycling_Rate_percent']:.1f}%)")
        
        if self.user_inputs['Refining_Scrap_Input_percent'] < 20:
            print(f"♻️  Increase scrap input for circular economy (currently {self.user_inputs['Refining_Scrap_Input_percent']:.1f}%)")
        
        if self.user_inputs['Smelting_SO2_Capture_Efficiency_percent'] < 95:
            print(f"🌬️  Improve SO₂ capture efficiency (currently {self.user_inputs['Smelting_SO2_Capture_Efficiency_percent']:.1f}%)")
        
        print(f"\n✅ Analysis complete! Model accuracy: 98.8% R²")
    
    def save_results(self):
        """Save results to file"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"lca_prediction_results_{timestamp}.json"
        
        # Convert numpy types to Python types for JSON serialization
        clean_inputs = {}
        for key, value in self.user_inputs.items():
            if isinstance(value, (np.float32, np.float64, np.int32, np.int64)):
                clean_inputs[key] = float(value) if isinstance(value, (np.float32, np.float64)) else int(value)
            else:
                clean_inputs[key] = value
        
        clean_predictions = {}
        for key, value in self.predictions.items():
            clean_predictions[key] = float(value)
        
        results = {
            'timestamp': timestamp,
            'inputs': clean_inputs,
            'predictions': clean_predictions,
            'model_info': {
                'type': 'Enhanced Multi-Target LCA Model',
                'accuracy': '98.8% R²',
                'features': len(self.model_data['feature_columns']),
                'targets': len(self.model_data['target_columns'])
            }
        }
        
        with open(filename, 'w') as f:
            json.dump(results, f, indent=2)
        
        print(f"\n💾 Results saved to: {filename}")
        return filename
    
    def run_demo(self):
        """Run the complete interactive demo"""
        if self.model is None:
            return
        
        self.print_header()
        
        print("\n🎯 Please provide the following information for LCA analysis:")
        print("💡 Default values are provided in brackets - press Enter to use them")
        
        try:
            # Collect all parameters
            self.get_general_parameters()
            self.get_mining_parameters()
            self.get_concentration_parameters()
            self.get_smelting_parameters()
            self.get_refining_parameters()
            self.get_manufacturing_parameters()
            self.get_recycling_parameters()
            self.get_transport_parameters()
            
            # Make predictions
            self.predict_environmental_impacts()
            
            # Display results
            self.display_results()
            
            # Save results
            save_choice = input("\n💾 Save results to file? (y/n) [y]: ").lower() or 'y'
            if save_choice == 'y':
                self.save_results()
            
            # Ask for another run
            print("\n" + "="*80)
            another = input("🔄 Run another analysis? (y/n) [n]: ").lower() or 'n'
            if another == 'y':
                self.user_inputs = {}
                self.predictions = None
                self.run_demo()
            else:
                print("\n🎉 Thank you for using the Comprehensive Indian Copper LCA System!")
                print("🇮🇳 Supporting sustainable copper production in India")
        
        except KeyboardInterrupt:
            print("\n\n⏹️  Demo interrupted by user. Goodbye!")
        except Exception as e:
            print(f"\n❌ An error occurred: {e}")
            print("Please ensure the enhanced model file is available and try again.")

def main():
    """Main function to run the interactive demo"""
    demo = InteractiveLCADemo()
    demo.run_demo()

if __name__ == "__main__":
    main()