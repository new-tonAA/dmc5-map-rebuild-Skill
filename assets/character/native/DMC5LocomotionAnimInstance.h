#pragma once

#include "Animation/AnimInstance.h"
#include "DMC5LocomotionAnimInstance.generated.h"

class UDMC5LocomotionData;
class UDMC5ChainData;
struct FDMC5LocomotionProxy;

UCLASS(Transient, BlueprintType)
class MOBILELIGHTSTUDY_API UDMC5LocomotionAnimInstance : public UAnimInstance
{
	GENERATED_BODY()

public:
	UPROPERTY(Transient, BlueprintReadOnly, Category = "DMC5|Locomotion")
	TObjectPtr<UDMC5LocomotionData> LocomotionData;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "DMC5|Chain")
	TObjectPtr<UDMC5ChainData> ChainData;

	UPROPERTY(Transient, BlueprintReadWrite, Category = "DMC5|Chain")
	bool bEnableChainSimulation = true;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "DMC5|Chain")
	float ChainMaxDisplacementCm = 0.0f;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "DMC5|Chain")
	float ChainMaxLengthErrorCm = 0.0f;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "DMC5|Chain")
	float ChainMaxPenetrationCm = 0.0f;

	void GetPreChainSkinningMatrices(TArray<FMatrix44f>& OutMatrices);

	UPROPERTY(Transient, BlueprintReadOnly, Category = "DMC5|Chain")
	int32 ChainSimulatedNodes = 0;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "DMC5|Chain")
	int32 ChainCollisionContacts = 0;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "DMC5|Chain")
	int32 ChainResetCount = 0;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "DMC5|Locomotion")
	float GroundSpeed = 0.0f;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "DMC5|Locomotion")
	FVector GaitWeights = FVector::ZeroVector;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "DMC5|Locomotion")
	float GaitPhase = 0.0f;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "DMC5|Locomotion")
	float PhaseRate = 0.0f;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "DMC5|Locomotion")
	float TransitionAlpha = 1.0f;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "DMC5|Locomotion")
	float MatchedDistanceCm = 0.0f;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "DMC5|Locomotion")
	float TraveledDistanceCm = 0.0f;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "DMC5|Locomotion")
	FName LocomotionState = NAME_None;

	UPROPERTY(Transient, BlueprintReadOnly, Category = "DMC5|Locomotion")
	int32 EvaluationCount = 0;

protected:
	virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override;
	virtual void DestroyAnimInstanceProxy(FAnimInstanceProxy* Proxy) override;
};
