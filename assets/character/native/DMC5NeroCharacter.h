#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "DMC5NeroCharacter.generated.h"

class UDMC5LocomotionData;
class UDMC5ChainData;

UCLASS()
class MOBILELIGHTSTUDY_API ADMC5NeroCharacter : public ACharacter
{

	GENERATED_BODY()

public:
	UDMC5LocomotionData* GetLocomotionData() const { return LocomotionData; }
	UDMC5ChainData* GetChainData() const { return ChainData; }

protected:
	virtual void BeginPlay() override;

	UPROPERTY(EditDefaultsOnly, Category = "DMC5 Animation")
	TObjectPtr<UDMC5LocomotionData> LocomotionData;

	UPROPERTY(EditDefaultsOnly, Category = "DMC5 Chain")
	TObjectPtr<UDMC5ChainData> ChainData;
};
