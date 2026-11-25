#include "G4MTRunManager.hh"
#include "G4RunManager.hh"
#include "physicsList.hh"
#include "simulationConfig.hh"
#include <nlohmann/json.hpp>
#include "detectorConstruction.hh"
#include "actionInitialization.hh"
#include "G4UImanager.hh"

#include <iostream>
#include <fstream>
#include <filesystem>
int main(int argc,char **argv){

    if (argc != 2 && argc != 3) {
        G4cerr << "Usage: " << argv[0]
            << " <config.json> [macro.mac]" << G4endl;
        return 1;
    }
    #ifdef G4MULTITHREADED
        G4MTRunManager *manager=new G4MTRunManager();
    
    #else
        G4RunManager *manager=new G4RunManager();
    
    #endif 


    std::string configJsonPath=argv[1];
    std::filesystem::path filePath=argv[1];

    std::filesystem::path updateJsonFilepath=filePath.parent_path()/"updated_config.json";


    std::ifstream configStream(configJsonPath);
    if (!configStream.is_open())
    {
        std::cerr << "Cannot open: " << configJsonPath << "\n";
        return 1;
    }

    nlohmann::json jsonConfig;
    configStream>>jsonConfig;

    SimulationConfig config;
    config.LoadFromJson(jsonConfig);
    config.parentFilePath=filePath.parent_path();
    config.Print();
    manager->SetUserInitialization(new DetectorConstruction(config,jsonConfig,updateJsonFilepath));

    manager->SetUserInitialization(new PhysicsList(config));
    manager->SetUserInitialization(new ActionInitialization(&config));
    G4UImanager * uiManager=G4UImanager::GetUIpointer();
    G4int status = 0;

    if (argc == 3) {
        G4String command = "/control/execute ";
        status = uiManager->ApplyCommand(command + argv[2]);

        if (status != 0) {
            G4cerr << "Error executing macro file: " << argv[2]
                << " (status " << status << ")" << G4endl;
        }
    }
    else {
        G4cerr << "No macro supplied: running 1000 gamma events with the GPS default energy. "
               << "Supply a macro to configure the X-ray energy spectrum." << G4endl;
        manager->Initialize();
        manager->BeamOn(1000);
    }

    delete manager;

    return status == 0 ? 0 : 1;

}
