#pragma once

#include "CoreMinimal.h"
#include "DMC5ChainData.h"

struct FPoseContext;

class FDMC5ChainSimulation
{
public:
	void Initialize(const UDMC5ChainData* Data);
	void PreUpdate(const FTransform& ComponentTransform, float DeltaSeconds, bool bEnabled);
	void Evaluate(FPoseContext& Output);

	float MaxDisplacementCm = 0.0f;
	float MaxLengthErrorCm = 0.0f;
	int32 SimulatedNodes = 0;
	int32 CollisionContacts = 0;
	int32 ResetCount = 0;
	float MaxPenetrationCm = 0.0f;

private:
	struct FColliderWorld
	{
		FVector First;
		FVector Second;
		float Radius;
	};

	struct FRuntimeGroup
	{
		TArray<int32> BoneIndexes;
		TArray<FVector> Positions;
		TArray<FVector> Velocities;
		TArray<FVector> PreviousTargets;
		TArray<float> Lengths;
	};

	TArray<FDMC5ChainGroup> Groups;
	TArray<FDMC5ChainCollider> Colliders;
	TArray<FDMC5ChainLink> Links;
	TArray<FRuntimeGroup> RuntimeGroups;
	TArray<FColliderWorld> PreviousColliders;
	FTransform ComponentToWorld = FTransform::Identity;
	FTransform PreviousComponentToWorld = FTransform::Identity;
	float FrameDelta = 0.0f;
	uint16 BoneSerial = 0;
	uint64 UpdateIndex = 0;
	uint64 SimulatedUpdateIndex = MAX_uint64;
	bool bSimulationEnabled = false;
	bool bResetPending = true;

	bool BindBones(FPoseContext& Output);
};
