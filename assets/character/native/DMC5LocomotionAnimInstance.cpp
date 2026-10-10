#include "DMC5LocomotionAnimInstance.h"

#include "DMC5LocomotionData.h"
#include "DMC5ChainData.h"
#include "DMC5ChainSimulation.h"
#include "DMC5NeroCharacter.h"
#include "Animation/AnimInstanceProxy.h"
#include "Animation/AnimSequence.h"
#include "Animation/AnimationPoseData.h"
#include "AnimationRuntime.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"

struct FDMC5LocomotionProxy : public FAnimInstanceProxy
{
	explicit FDMC5LocomotionProxy(UAnimInstance* Instance) : FAnimInstanceProxy(Instance) {}

	FDMC5SourceGaitClip Clips[6];
	FVector Weights = FVector(1.0, 0.0, 0.0);
	float GroundSpeed = 0.0f;
	float Phase = 0.0f;
	float PhaseRate = 0.0f;
	float IdleTime = 0.0f;
	float StartDistance = 0.0f;
	float TransitionTime = 0.2f;
	float TransitionDuration = 0.2f;
	float MovingSpeedThreshold = 10.0f;
	float RunStartSpeedThreshold = 400.0f;
	float StartExitPhases[2] = {0.0f, 0.0f};
	float MatchedDistance = 0.0f;
	float TraveledDistance = 0.0f;
	int32 State = 0;
	int32 StartIndex = 4;
	int32 EvaluationCount = 0;
	uint16 PoseSerial = 0;
	bool bValid = false;
	bool bCaptureTransition = false;
	bool bHasLocation = false;
	FVector PreviousLocation = FVector::ZeroVector;
	TArray<FTransform> LastPose;
	TArray<FTransform> TransitionPose;
	FDMC5ChainSimulation ChainSimulation;

	virtual void Initialize(UAnimInstance* Instance) override
	{
		FAnimInstanceProxy::Initialize(Instance);
		Weights = FVector(1.0, 0.0, 0.0);
		GroundSpeed = 0.0f;
		Phase = 0.0f;
		PhaseRate = 0.0f;
		IdleTime = 0.0f;
		StartDistance = 0.0f;
		MatchedDistance = 0.0f;
		TraveledDistance = 0.0f;
		State = 0;
		StartIndex = 4;
		EvaluationCount = 0;
		PoseSerial = 0;
		bCaptureTransition = false;
		bHasLocation = false;
		LastPose.Reset();
		TransitionPose.Reset();
		UDMC5LocomotionAnimInstance* Locomotion = Cast<UDMC5LocomotionAnimInstance>(Instance);
		ADMC5NeroCharacter* Character = Cast<ADMC5NeroCharacter>(Instance->GetOwningActor());
		UDMC5LocomotionData* Data = Character ? Character->GetLocomotionData() : nullptr;
		Locomotion->LocomotionData = Data;
		Locomotion->ChainData = Character ? Character->GetChainData() : nullptr;
		ChainSimulation.Initialize(Locomotion->ChainData);
		bValid = Data && Data->IsValid(GetSkeleton());
		if (!bValid)
		{
			return;
		}
		Clips[0] = Data->Idle;
		Clips[1] = Data->Walk;
		Clips[2] = Data->Jog;
		Clips[3] = Data->Run;
		Clips[4] = Data->WalkStart;
		Clips[5] = Data->RunStart;
		TransitionDuration = FMath::Max(0.0f, Data->TransitionDuration);
		TransitionTime = TransitionDuration;
		MovingSpeedThreshold = Data->MovingSpeedThreshold;
		RunStartSpeedThreshold = Data->RunStartSpeedThreshold;
		StartExitPhases[0] = Data->WalkStartExitPhase;
		StartExitPhases[1] = Data->RunStartExitPhase;
	}

	float LoopDistance(float SamplePhase) const
	{
		return Weights.X * Clips[1].DistanceAtPhase(SamplePhase)
			+ Weights.Y * Clips[2].DistanceAtPhase(SamplePhase)
			+ Weights.Z * Clips[3].DistanceAtPhase(SamplePhase);
	}

	float FindPhase(float Distance, int32 ClipIndex = INDEX_NONE) const
	{
		float Lower = 0.0f;
		float Upper = 1.0f;
		for (int32 Iteration = 0; Iteration < 24; ++Iteration)
		{
			const float Middle = (Lower + Upper) * 0.5f;
			const float SampleDistance = ClipIndex == INDEX_NONE ? LoopDistance(Middle) : Clips[ClipIndex].DistanceAtPhase(Middle);
			if (SampleDistance < Distance)
			{
				Lower = Middle;
			}
			else
			{
				Upper = Middle;
			}
		}
		return (Lower + Upper) * 0.5f;
	}

	void BeginTransition(int32 NewState)
	{
		State = NewState;
		TransitionTime = 0.0f;
		bCaptureTransition = true;
	}

	void UpdateWeights()
	{
		const float WalkSpeed = Clips[1].TotalDistance() / Clips[1].Duration();
		const float JogSpeed = Clips[2].TotalDistance() / Clips[2].Duration();
		const float RunSpeed = Clips[3].TotalDistance() / Clips[3].Duration();
		if (GroundSpeed <= JogSpeed)
		{
			const float Blend = FMath::Clamp((GroundSpeed - WalkSpeed) / (JogSpeed - WalkSpeed), 0.0f, 1.0f);
			Weights = FVector(1.0f - Blend, Blend, 0.0f);
		}
		else
		{
			const float Blend = FMath::Clamp((GroundSpeed - JogSpeed) / (RunSpeed - JogSpeed), 0.0f, 1.0f);
			Weights = FVector(0.0f, 1.0f - Blend, Blend);
		}
	}

	void AdvanceLoop(float Distance, float DeltaSeconds)
	{
		const float Total = LoopDistance(1.0f);
		const float Initial = LoopDistance(Phase);
		const float Target = Initial + Distance;
		const int32 Cycles = FMath::FloorToInt(Target / Total);
		const float NewPhase = FindPhase(FMath::Fmod(Target, Total));
		PhaseRate = DeltaSeconds > SMALL_NUMBER ? (Cycles + NewPhase - Phase) / DeltaSeconds : 0.0f;
		MatchedDistance += Cycles * Total + LoopDistance(NewPhase) - Initial;
		Phase = NewPhase;
	}

	virtual void PreUpdate(UAnimInstance* Instance, float DeltaSeconds) override
	{
		FAnimInstanceProxy::PreUpdate(Instance, DeltaSeconds);
		UDMC5LocomotionAnimInstance* Locomotion = CastChecked<UDMC5LocomotionAnimInstance>(Instance);
		ChainSimulation.PreUpdate(Instance->GetSkelMeshComponent()->GetComponentTransform(), DeltaSeconds, Locomotion->bEnableChainSimulation);
		ADMC5NeroCharacter* Character = Cast<ADMC5NeroCharacter>(Instance->GetOwningActor());
		if (!bValid || !Character)
		{
			return;
		}
		const UCharacterMovementComponent* Movement = Character->GetCharacterMovement();
		const FVector Location = Character->GetActorLocation();
		float Distance = bHasLocation ? FVector::Dist2D(Location, PreviousLocation) : 0.0f;
		PreviousLocation = Location;
		bHasLocation = true;
		GroundSpeed = Character->GetVelocity().Size2D();
		if (Movement->IsFalling())
		{
			PhaseRate = 0.0f;
			return;
		}
		if (Distance > FMath::Max(GroundSpeed, Movement->MaxWalkSpeed) * FMath::Max(DeltaSeconds, 0.0f) * 3.0f + 50.0f)
		{
			Distance = 0.0f;
		}
		IdleTime = FMath::Fmod(IdleTime + DeltaSeconds, Clips[0].Duration());
		TransitionTime = FMath::Min(TransitionTime + DeltaSeconds, TransitionDuration);
		PhaseRate = 0.0f;
		if (GroundSpeed <= MovingSpeedThreshold)
		{
			if (State != 0)
			{
				BeginTransition(0);
			}
			return;
		}
		UpdateWeights();
		if (State == 0)
		{
			const float Input = FMath::Clamp(Character->GetLastMovementInputVector().Size2D(), 0.0f, 1.0f);
			const float IntendedSpeed = FMath::Max(GroundSpeed, Movement->MaxWalkSpeed * Input);
			StartIndex = IntendedSpeed > RunStartSpeedThreshold ? 5 : 4;
			StartDistance = 0.0f;
			Phase = 0.0f;
			BeginTransition(1);
		}
		TraveledDistance += Distance;
		if (State == 1)
		{
			const float Remaining = Clips[StartIndex].TotalDistance() - StartDistance;
			const float Consumed = FMath::Min(Distance, Remaining);
			StartDistance += Consumed;
			MatchedDistance += Consumed;
			const float NewPhase = FindPhase(StartDistance, StartIndex);
			PhaseRate = DeltaSeconds > SMALL_NUMBER ? (NewPhase - Phase) / DeltaSeconds : 0.0f;
			Phase = NewPhase;
			if (StartDistance >= Clips[StartIndex].TotalDistance() - 0.001f)
			{
				Phase = StartExitPhases[StartIndex - 4];
				BeginTransition(2);
				AdvanceLoop(Distance - Consumed, DeltaSeconds);
			}
		}
		else
		{
			AdvanceLoop(Distance, DeltaSeconds);
		}
	}

	void Sample(int32 ClipIndex, float Time, FPoseContext& Output) const
	{
		Output.ResetToRefPose();
		FAnimationPoseData PoseData(Output);
		Clips[ClipIndex].Sequence->GetAnimationPose(PoseData, FAnimExtractContext(static_cast<double>(Time), false));
	}

	virtual bool Evaluate(FPoseContext& Output) override
	{
		if (!bValid)
		{
			Output.ResetToRefPose();
			return true;
		}
		if (State == 0)
		{
			Sample(0, IdleTime, Output);
		}
		else if (State == 1)
		{
			Sample(StartIndex, Phase * Clips[StartIndex].Duration(), Output);
		}
		else
		{
			FPoseContext WalkPose(Output);
			FPoseContext JogPose(Output);
			FPoseContext RunPose(Output);
			Sample(1, Phase * Clips[1].Duration(), WalkPose);
			Sample(2, Phase * Clips[2].Duration(), JogPose);
			Sample(3, Phase * Clips[3].Duration(), RunPose);
			const FCompactPose* Poses[] = {&WalkPose.Pose, &JogPose.Pose, &RunPose.Pose};
			const FBlendedCurve* Curves[] = {&WalkPose.Curve, &JogPose.Curve, &RunPose.Curve};
			const UE::Anim::FStackAttributeContainer* Attributes[] = {&WalkPose.CustomAttributes, &JogPose.CustomAttributes, &RunPose.CustomAttributes};
			const float BlendWeights[] = {static_cast<float>(Weights.X), static_cast<float>(Weights.Y), static_cast<float>(Weights.Z)};
			FAnimationPoseData PoseData(Output);
			FAnimationRuntime::BlendPosesTogetherIndirect(MakeArrayView(Poses), MakeArrayView(Curves), MakeArrayView(Attributes), MakeArrayView(BlendWeights), PoseData);
		}
		const uint16 Serial = Output.Pose.GetBoneContainer().GetSerialNumber();
		if (Serial != PoseSerial || LastPose.Num() != Output.Pose.GetNumBones())
		{
			LastPose.Reset();
			TransitionPose.Reset();
			PoseSerial = Serial;
		}
		if (bCaptureTransition)
		{
			TransitionPose = LastPose;
			bCaptureTransition = false;
		}
		const float Alpha = TransitionDuration > SMALL_NUMBER ? FMath::Clamp(TransitionTime / TransitionDuration, 0.0f, 1.0f) : 1.0f;
		if (Alpha < 1.0f && TransitionPose.Num() == Output.Pose.GetNumBones())
		{
			for (FCompactPoseBoneIndex BoneIndex : Output.Pose.ForEachBoneIndex())
			{
				FTransform Blended;
				Blended.Blend(TransitionPose[BoneIndex.GetInt()], Output.Pose[BoneIndex], Alpha);
				Output.Pose[BoneIndex] = Blended;
			}
		}
		Output.Pose.NormalizeRotations();
		LastPose.SetNumUninitialized(Output.Pose.GetNumBones());
		for (FCompactPoseBoneIndex BoneIndex : Output.Pose.ForEachBoneIndex())
		{
			LastPose[BoneIndex.GetInt()] = Output.Pose[BoneIndex];
		}
		ChainSimulation.Evaluate(Output);
		++EvaluationCount;
		return true;
	}

	void CopyDiagnostics(UDMC5LocomotionAnimInstance* Instance) const
	{
		Instance->GroundSpeed = GroundSpeed;
		Instance->GaitWeights = Weights;
		Instance->GaitPhase = Phase;
		Instance->PhaseRate = PhaseRate;
		Instance->TransitionAlpha = TransitionDuration > SMALL_NUMBER ? FMath::Clamp(TransitionTime / TransitionDuration, 0.0f, 1.0f) : 1.0f;
		Instance->MatchedDistanceCm = MatchedDistance;
		Instance->TraveledDistanceCm = TraveledDistance;
		Instance->EvaluationCount = EvaluationCount;
		Instance->ChainMaxDisplacementCm = ChainSimulation.MaxDisplacementCm;
		Instance->ChainMaxLengthErrorCm = ChainSimulation.MaxLengthErrorCm;
		Instance->ChainMaxPenetrationCm = ChainSimulation.MaxPenetrationCm;
		Instance->ChainSimulatedNodes = ChainSimulation.SimulatedNodes;
		Instance->ChainCollisionContacts = ChainSimulation.CollisionContacts;
		Instance->ChainResetCount = ChainSimulation.ResetCount;
		Instance->LocomotionState = State == 0 ? FName(TEXT("Idle")) : State == 2 ? FName(TEXT("Loop"))
			: StartIndex == 4 ? FName(TEXT("WalkStart")) : FName(TEXT("RunStart"));
	}

	virtual void PostUpdate(UAnimInstance* Instance) const override
	{
		FAnimInstanceProxy::PostUpdate(Instance);
		CopyDiagnostics(CastChecked<UDMC5LocomotionAnimInstance>(Instance));
	}

	virtual void PostEvaluate(UAnimInstance* Instance) override
	{
		FAnimInstanceProxy::PostEvaluate(Instance);
		CopyDiagnostics(CastChecked<UDMC5LocomotionAnimInstance>(Instance));
	}
};

FAnimInstanceProxy* UDMC5LocomotionAnimInstance::CreateAnimInstanceProxy()
{
	return new FDMC5LocomotionProxy(this);
}

void UDMC5LocomotionAnimInstance::DestroyAnimInstanceProxy(FAnimInstanceProxy* Proxy)
{
	delete static_cast<FDMC5LocomotionProxy*>(Proxy);
}

void UDMC5LocomotionAnimInstance::GetPreChainSkinningMatrices(TArray<FMatrix44f>& OutMatrices)
{
	FDMC5LocomotionProxy& Proxy = GetProxyOnGameThread<FDMC5LocomotionProxy>();
	const FBoneContainer& Bones = Proxy.GetRequiredBones();
	USkeletalMesh* Mesh = GetSkelMeshComponent() ? GetSkelMeshComponent()->GetSkeletalMeshAsset() : nullptr;
	if (!Mesh || Proxy.LastPose.Num() != Bones.GetCompactPoseNumBones())
	{
		OutMatrices.Reset();
		return;
	}
	OutMatrices.Init(FMatrix44f::Identity, Mesh->GetRefSkeleton().GetNum());
	TArray<FTransform> ComponentPose;
	ComponentPose.SetNum(Proxy.LastPose.Num());
	for (int32 Index = 0; Index < Proxy.LastPose.Num(); ++Index)
	{
		const int32 Parent = Bones.GetParentBoneIndex(FCompactPoseBoneIndex(Index)).GetInt();
		ComponentPose[Index] = Parent >= 0 ? Proxy.LastPose[Index] * ComponentPose[Parent] : Proxy.LastPose[Index];
		const int32 MeshIndex = Bones.GetBoneIndicesArray()[Index];
		OutMatrices[MeshIndex] = Mesh->GetRefBasesInvMatrix()[MeshIndex] * FMatrix44f(ComponentPose[Index].ToMatrixWithScale());
	}
}
