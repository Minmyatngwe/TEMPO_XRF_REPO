#include "runAction.hh"
#include "browserTrackExporter.hh"
#include "G4Exception.hh"
#include "G4Threading.hh"
RunAction::RunAction(SimulationConfig & config):fConfig{&config}{


    auto *analysisManager=G4AnalysisManager::Instance();
    analysisManager->SetNtupleMerging(true);

    analysisManager->CreateH1("Edep", "Total Energy Deposited", 10000, 0., 100);   
    analysisManager->CreateNtuple("MyTree", "Energy deposition"); 
    analysisManager->CreateNtupleIColumn("EventId"); 
    analysisManager->CreateNtupleIColumn("rootId");  
    analysisManager->CreateNtupleDColumn("Energy"); 
    analysisManager->CreateNtupleDColumn("Weight");  
    analysisManager->FinishNtuple();


};


RunAction::~RunAction()=default;

void RunAction::BeginOfRunAction(const G4Run *run){
    auto *analysisManager=G4AnalysisManager::Instance();
    if(!analysisManager->OpenFile(fConfig->parentFilePath+"/simulation.root")){
        G4ExceptionDescription msg;
        msg << "Cannot open ROOT file for writing: "
            << fConfig->parentFilePath+"/simulation.root";
        G4Exception(
            "RunAction::BeginOfRunAction",
            "FileOpenError",
            FatalException,
            msg
        );
    }

    if(!G4Threading::IsWorkerThread()){
        BrowserTrackExporter::Instance().Clear();
        
        BrowserTrackExporter::Instance().SetMaxEvents(0);

    }
}

void RunAction::EndOfRunAction(const G4Run * run){

    auto *analysisManager=G4AnalysisManager::Instance();
    const G4bool writeOK = analysisManager->Write();
    const G4bool closeOK = analysisManager->CloseFile();
    if (!writeOK || !closeOK) {
        G4Exception(
            "RunAction::EndOfRunAction",
            "RootSaveFailed",
            FatalException,
            "Failed to write or close simulation.root."
        );
    }
    if(!IsMaster()){
        return;
    }

    BrowserTrackExporter::Instance().Write("../../roboaixrf/vis/public/xrf_tracks.json");
    G4cout<<"Done recording"<<G4endl;

}
