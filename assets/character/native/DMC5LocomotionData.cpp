#include "DMC5LocomotionData.h"

#include "Animation/AnimSequence.h"

bool FDMC5SourceGaitClip::IsValid(const USkeleton* Skeleton) const
{
	if (!Sequence || Sequence->GetSkeleton() != Skeleton || Sequence->IsValidAdditive()
		|| Duration() <= 0.0f || RootDistanceCurveCm.Num() < 2)
	{
		return false;
	}
	float Previous = 0.0f;
	for (float Distance : RootDistanceCurveCm)
	{
		if (!FMath::IsFinite(Distance) || Distance < Previous)
		{
			return false;
		}
		Previous = Distance;
	}
	return FMath::IsNearlyZero(RootDistanceCurveCm[0]);
}

float FDMC5SourceGaitClip::DistanceAtPhase(float Phase) const
{
	if (RootDistanceCurveCm.Num() < 2)
	{
		return 0.0f;
	}
	const float Frame = FMath::Clamp(Phase, 0.0f, 1.0f) * (RootDistanceCurveCm.Num() - 1);
	const int32 Lower = FMath::FloorToInt(Frame);
	const int32 Upper = FMath::Min(Lower + 1, RootDistanceCurveCm.Num() - 1);
	return FMath::Lerp(RootDistanceCurveCm[Lower], RootDistanceCurveCm[Upper], Frame - Lower);
}

float FDMC5SourceGaitClip::TotalDistance() const
{
	return RootDistanceCurveCm.IsEmpty() ? 0.0f : RootDistanceCurveCm.Last();
}

float FDMC5SourceGaitClip::Duration() const
{
	return Sequence ? Sequence->GetPlayLength() : 0.0f;
}

bool UDMC5LocomotionData::IsValid(const USkeleton* Skeleton) const
{
	return Skeleton && Idle.IsValid(Skeleton) && Walk.IsValid(Skeleton) && Jog.IsValid(Skeleton)
		&& Run.IsValid(Skeleton) && WalkStart.IsValid(Skeleton) && RunStart.IsValid(Skeleton)
		&& Walk.TotalDistance() > 0.0f && Jog.TotalDistance() / Jog.Duration() > Walk.TotalDistance() / Walk.Duration()
		&& Run.TotalDistance() / Run.Duration() > Jog.TotalDistance() / Jog.Duration()
		&& WalkStart.TotalDistance() > 0.0f && RunStart.TotalDistance() > 0.0f
		&& FMath::IsFinite(TransitionDuration) && TransitionDuration >= 0.0f
		&& FMath::IsFinite(MovingSpeedThreshold) && MovingSpeedThreshold >= 0.0f
		&& FMath::IsFinite(RunStartSpeedThreshold) && RunStartSpeedThreshold >= MovingSpeedThreshold
		&& FMath::IsFinite(WalkStartExitPhase) && WalkStartExitPhase >= 0.0f && WalkStartExitPhase <= 1.0f
		&& FMath::IsFinite(RunStartExitPhase) && RunStartExitPhase >= 0.0f && RunStartExitPhase <= 1.0f;
}
